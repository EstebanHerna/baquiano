"""Acceso a la tabla unica de DynamoDB.

Toda operacion sobre datos de un usuario recibe el id que sale del token de
Cognito (nunca del cuerpo de la peticion), y la llave de particion es
USER#<id>. Asi el aislamiento entre usuarios es estructural.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from baquiano import config
from baquiano.domain.estados import METRICA_POR_ESTADO, Estado, TransicionInvalida, origenes_validos

_dynamo = None


def _tabla():
    global _dynamo
    if _dynamo is None:
        _dynamo = boto3.resource("dynamodb", region_name=config.REGION)
    return _dynamo.Table(config.TABLA)


def _cliente():
    # El cliente del recurso serializa tipos Python (str, int, dict) automaticamente.
    return _tabla().meta.client


def ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def mes_actual() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def ttl_en_dias(dias: int) -> int:
    return int(time.time()) + dias * 86400


def _limpiar(item: dict[str, Any]) -> dict[str, Any]:
    """Convierte Decimal a int/float para serializar a JSON."""
    out = {}
    for k, v in item.items():
        if isinstance(v, Decimal):
            out[k] = int(v) if v == v.to_integral_value() else float(v)
        elif isinstance(v, dict):
            out[k] = _limpiar(v)
        elif isinstance(v, list):
            out[k] = [_limpiar(x) if isinstance(x, dict) else x for x in v]
        else:
            out[k] = v
    return out


class ErrorCuota(Exception):
    pass


class NoEncontrado(Exception):
    pass


class Repo:
    def __init__(self, user_id: str):
        if not user_id:
            raise ValueError("user_id requerido")
        self.user_id = user_id
        self.pk = f"USER#{user_id}"

    # ---------- perfil ----------

    def perfil(self) -> dict[str, Any]:
        r = _tabla().get_item(Key={"pk": self.pk, "sk": "PROFILE"})
        return _limpiar(r.get("Item") or {"idioma": "es", "accesibilidad": []})

    def guardar_perfil(self, idioma: str, accesibilidad: list[str], correo: str | None = None) -> None:
        item = {"pk": self.pk, "sk": "PROFILE", "idioma": idioma, "accesibilidad": accesibilidad}
        if correo:
            item["correo"] = correo
        _tabla().put_item(Item=item)

    # ---------- cuota ----------

    def consumir_cuota(self, limite: int) -> int:
        hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            r = _tabla().update_item(
                Key={"pk": f"QUOTA#{self.user_id}", "sk": hoy},
                UpdateExpression="ADD usados :uno SET expiraEn = :ttl",
                ConditionExpression="attribute_not_exists(usados) OR usados < :lim",
                ExpressionAttributeValues={":uno": 1, ":lim": limite, ":ttl": ttl_en_dias(2)},
                ReturnValues="UPDATED_NEW",
            )
            return int(r["Attributes"]["usados"])
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ErrorCuota("Cuota diaria agotada") from e
            raise

    # ---------- expedientes ----------

    def crear_expediente(self, tramite_id: str, nombre_tramite: str) -> dict[str, Any]:
        exp_id = uuid.uuid4().hex[:12]
        ts = ahora_iso()
        item = {
            "pk": self.pk,
            "sk": f"EXP#{exp_id}",
            "tipo": "EXPEDIENTE",
            "expId": exp_id,
            "tramiteId": tramite_id,
            "nombreTramite": nombre_tramite,
            "estado": Estado.DIAGNOSTICO.value,
            "resumen": "",
            "creado": ts,
            "ultimaActividad": ts,
            "gsi1pk": "ACTIVO",
            "gsi1sk": ts,
        }
        transacciones = [
            {"Put": {"TableName": config.TABLA, "Item": item,
                     "ConditionExpression": "attribute_not_exists(pk)"}}
        ]
        metrica = self._incrementar_metrica(tramite_id, "iniciados")
        if metrica:
            transacciones.append(metrica)
        _cliente().transact_write_items(TransactItems=transacciones)
        self.registrar_evento(exp_id, "creado", {"tramiteId": tramite_id})
        return item

    def listar_expedientes(self) -> list[dict[str, Any]]:
        r = _tabla().query(
            KeyConditionExpression=Key("pk").eq(self.pk) & Key("sk").begins_with("EXP#"),
        )
        return [_limpiar(i) for i in r["Items"] if i.get("tipo") == "EXPEDIENTE"]

    def obtener_expediente(self, exp_id: str) -> dict[str, Any]:
        r = _tabla().query(KeyConditionExpression=Key("pk").eq(self.pk) & Key("sk").begins_with(f"EXP#{exp_id}"))
        items = [_limpiar(i) for i in r["Items"]]
        base = next((i for i in items if i.get("tipo") == "EXPEDIENTE"), None)
        if not base:
            raise NoEncontrado(exp_id)
        base["requisitos"] = sorted(
            (i for i in items if i.get("tipo") == "REQUISITO"), key=lambda x: x["reqId"]
        )
        eventos = sorted((i for i in items if i.get("tipo") == "EVENTO"), key=lambda x: x["sk"])
        base["eventos"] = eventos[-20:]
        return base

    def cambiar_estado(self, exp_id: str, tramite_id: str, nuevo: Estado | str) -> None:
        nuevo_e = Estado(nuevo)
        origenes = origenes_validos(nuevo_e)
        valores: dict[str, Any] = {":nuevo": nuevo_e.value, ":ts": ahora_iso()}
        cond_partes = []
        for i, o in enumerate(origenes):
            valores[f":o{i}"] = o
            cond_partes.append(f":o{i}")
        update = "SET estado = :nuevo, ultimaActividad = :ts"
        if nuevo_e in (Estado.CERRADO, Estado.INACTIVO):
            update += " REMOVE gsi1pk, gsi1sk"
            if nuevo_e == Estado.CERRADO:
                update = update.replace(" REMOVE", ", expiraEn = :ttl REMOVE")
                valores[":ttl"] = ttl_en_dias(config.DIAS_RETENCION_CERRADO)
        else:
            update += ", gsi1pk = :activo, gsi1sk = :ts"
            valores[":activo"] = "ACTIVO"
        items = [
            {
                "Update": {
                    "TableName": config.TABLA,
                    "Key": {"pk": self.pk, "sk": f"EXP#{exp_id}"},
                    "UpdateExpression": update,
                    "ConditionExpression": f"attribute_exists(pk) AND estado IN ({', '.join(cond_partes)})",
                    "ExpressionAttributeValues": valores,
                }
            }
        ]
        metrica = METRICA_POR_ESTADO.get(nuevo_e)
        if metrica:
            incremento = self._incrementar_metrica(tramite_id, metrica)
            if incremento:
                items.append(incremento)
        try:
            _cliente().transact_write_items(TransactItems=items)
        except ClientError as e:
            if e.response["Error"]["Code"] == "TransactionCanceledException":
                raise TransicionInvalida(f"Transicion a {nuevo_e.value} no permitida") from e
            raise
        self.registrar_evento(exp_id, "estado", {"nuevo": nuevo_e.value})

    def _incrementar_metrica(self, tramite_id: str, metrica: str) -> dict[str, Any] | None:
        if self.user_id in config.USUARIOS_PRUEBA:
            return None
        return _incremento_metrica(tramite_id, metrica)

    def tocar(self, exp_id: str) -> None:
        """Registra actividad; solo mueve el indice de inactividad si el expediente sigue activo."""
        ts = ahora_iso()
        try:
            _tabla().update_item(
                Key={"pk": self.pk, "sk": f"EXP#{exp_id}"},
                UpdateExpression="SET ultimaActividad = :ts, gsi1sk = :ts",
                ConditionExpression="attribute_exists(gsi1pk)",
                ExpressionAttributeValues={":ts": ts},
            )
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

    def expirar_hijos(self, exp_id: str) -> None:
        """Al cerrar, requisitos y eventos expiran junto con el expediente."""
        ttl = ttl_en_dias(config.DIAS_RETENCION_CERRADO)
        r = _tabla().query(
            KeyConditionExpression=Key("pk").eq(self.pk) & Key("sk").begins_with(f"EXP#{exp_id}#"),
            ProjectionExpression="pk, sk",
        )
        for i in r["Items"]:
            _tabla().update_item(
                Key={"pk": i["pk"], "sk": i["sk"]},
                UpdateExpression="SET expiraEn = :ttl",
                ExpressionAttributeValues={":ttl": ttl},
            )

    def actualizar_campos(self, exp_id: str, campos: dict[str, Any]) -> None:
        permitidos = {"resumen", "numeroRadicado", "fechaRadicado", "fechaLimite", "tipoPeticion", "entidad"}
        sets, valores, nombres = [], {}, {}
        for i, (k, v) in enumerate(campos.items()):
            if k not in permitidos:
                raise ValueError(f"Campo no permitido: {k}")
            sets.append(f"#c{i} = :v{i}")
            nombres[f"#c{i}"] = k
            valores[f":v{i}"] = v
        if not sets:
            return
        _tabla().update_item(
            Key={"pk": self.pk, "sk": f"EXP#{exp_id}"},
            UpdateExpression="SET " + ", ".join(sets),
            ConditionExpression="attribute_exists(pk)",
            ExpressionAttributeNames=nombres,
            ExpressionAttributeValues=valores,
        )

    # ---------- requisitos ----------

    def actualizar_requisito(self, exp_id: str, req_id: str, estado: str, motivo: str = "", descripcion: str = "") -> None:
        if estado not in {"PENDIENTE", "VALIDO", "RECHAZADO"}:
            raise ValueError("estado de requisito invalido")
        item = {
            "pk": self.pk,
            "sk": f"EXP#{exp_id}#REQ#{req_id}",
            "tipo": "REQUISITO",
            "reqId": req_id,
            "estado": estado,
            "motivo": motivo[:500],
            "actualizado": ahora_iso(),
        }
        if descripcion:
            item["descripcion"] = descripcion[:300]
        _tabla().put_item(Item=item)
        self.registrar_evento(exp_id, "requisito", {"reqId": req_id, "estado": estado})

    # ---------- revisiones de documentos ----------

    def guardar_revision(self, exp_id: str, doc_id: str, datos: dict[str, Any]) -> None:
        _tabla().put_item(
            Item={
                "pk": self.pk,
                "sk": f"EXP#{exp_id}#DOC#{doc_id}",
                "tipo": "REVISION",
                "docId": doc_id,
                "actualizado": ahora_iso(),
                "expiraEn": ttl_en_dias(7),
                **datos,
            }
        )

    def obtener_revision(self, exp_id: str, doc_id: str) -> dict[str, Any]:
        r = _tabla().get_item(Key={"pk": self.pk, "sk": f"EXP#{exp_id}#DOC#{doc_id}"})
        if "Item" not in r:
            raise NoEncontrado(doc_id)
        return _limpiar(r["Item"])

    def registrar_recordatorio(self, exp_id: str, nombre: str, cuando_iso: str) -> None:
        _tabla().put_item(
            Item={
                "pk": self.pk,
                "sk": f"EXP#{exp_id}#REC#{nombre}",
                "tipo": "RECORDATORIO",
                "nombre": nombre,
                "cuando": cuando_iso,
                "expiraEn": ttl_en_dias(120),
            }
        )

    def nombres_recordatorios(self) -> list[str]:
        r = _tabla().query(KeyConditionExpression=Key("pk").eq(self.pk))
        return [i["nombre"] for i in r["Items"] if i.get("tipo") == "RECORDATORIO"]

    # ---------- eventos (bitacora) ----------

    def registrar_evento(self, exp_id: str, tipo: str, detalle: dict[str, Any]) -> None:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        _tabla().put_item(
            Item={
                "pk": self.pk,
                "sk": f"EXP#{exp_id}#EVT#{ts}",
                "tipo": "EVENTO",
                "evento": tipo,
                "detalle": detalle,
                "fecha": ahora_iso(),
            }
        )

    # ---------- propuestas que requieren confirmacion ----------

    def crear_propuesta(self, exp_id: str, accion: str, datos: dict[str, Any], resumen: str) -> str:
        prop_id = uuid.uuid4().hex[:10]
        _tabla().put_item(
            Item={
                "pk": self.pk,
                "sk": f"PROP#{prop_id}",
                "tipo": "PROPUESTA",
                "propId": prop_id,
                "expId": exp_id,
                "accion": accion,
                "datos": datos,
                "resumen": resumen,
                "estado": "PENDIENTE",
                "expiraEn": ttl_en_dias(1),
            }
        )
        return prop_id

    def obtener_propuesta(self, prop_id: str) -> dict[str, Any]:
        r = _tabla().get_item(
            Key={"pk": self.pk, "sk": f"PROP#{prop_id}"},
            ConsistentRead=True,
        )
        item = r.get("Item")
        if not item or item.get("estado") != "PENDIENTE":
            raise NoEncontrado(prop_id)
        return _limpiar(item)

    def tomar_propuesta(self, prop_id: str) -> dict[str, Any]:
        """Marca la propuesta como usada y la devuelve; falla si ya se uso o no existe."""
        try:
            r = _tabla().update_item(
                Key={"pk": self.pk, "sk": f"PROP#{prop_id}"},
                UpdateExpression="SET estado = :usada",
                ConditionExpression="attribute_exists(pk) AND estado = :pend",
                ExpressionAttributeValues={":usada": "USADA", ":pend": "PENDIENTE"},
                ReturnValues="ALL_NEW",
            )
            return _limpiar(r["Attributes"])
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise NoEncontrado(prop_id) from e
            raise

    # ---------- borrado total (habeas data) ----------

    def todas_las_llaves(self) -> list[dict[str, str]]:
        llaves: list[dict[str, str]] = []
        kwargs: dict[str, Any] = {"KeyConditionExpression": Key("pk").eq(self.pk), "ProjectionExpression": "pk, sk"}
        while True:
            r = _tabla().query(**kwargs)
            llaves.extend({"pk": i["pk"], "sk": i["sk"]} for i in r["Items"])
            if "LastEvaluatedKey" not in r:
                break
            kwargs["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        return llaves

    def borrar_todo(self) -> int:
        llaves = self.todas_las_llaves()
        with _tabla().batch_writer() as batch:
            for k in llaves:
                batch.delete_item(Key=k)
        return len(llaves)


# ---------- datos compartidos (sin datos personales) ----------



def _incremento_metrica(tramite_id: str, metrica: str) -> dict[str, Any]:
    return {
        "Update": {
            "TableName": config.TABLA,
            "Key": {"pk": "MET", "sk": f"{tramite_id}#{mes_actual()}"},
            "UpdateExpression": "ADD #m :uno SET tramiteId = :t, mes = :mes",
            "ExpressionAttributeNames": {"#m": metrica},
            "ExpressionAttributeValues": {":uno": 1, ":t": tramite_id, ":mes": mes_actual()},
        }
    }


def metricas() -> list[dict[str, Any]]:
    r = _tabla().query(KeyConditionExpression=Key("pk").eq("MET"))
    return [_limpiar(i) for i in r["Items"]]


def ficha_tramite(tramite_id: str) -> dict[str, Any] | None:
    r = _tabla().get_item(Key={"pk": "CAT", "sk": tramite_id})
    item = r.get("Item")
    return _limpiar(item["ficha"]) if item else None


def listar_fichas() -> list[dict[str, Any]]:
    r = _tabla().query(KeyConditionExpression=Key("pk").eq("CAT"))
    return [_limpiar(i["ficha"]) for i in r["Items"]]


def guardar_ficha(ficha: dict[str, Any]) -> None:
    _tabla().put_item(Item={"pk": "CAT", "sk": ficha["id"], "ficha": ficha})


def cache_get(llave: str) -> dict[str, Any] | None:
    r = _tabla().get_item(Key={"pk": "CACHE", "sk": llave})
    item = r.get("Item")
    if not item or int(item.get("expiraEn", 0)) < int(time.time()):
        return None
    return _limpiar(item["valor"])


def cache_put(llave: str, valor: dict[str, Any], horas: int = 24) -> None:
    _tabla().put_item(
        Item={"pk": "CACHE", "sk": llave, "valor": valor, "expiraEn": int(time.time()) + horas * 3600}
    )


def expedientes_inactivos(antes_de_iso: str) -> list[dict[str, Any]]:
    r = _tabla().query(
        IndexName="gsi1",
        KeyConditionExpression=Key("gsi1pk").eq("ACTIVO") & Key("gsi1sk").lt(antes_de_iso),
    )
    return [_limpiar(i) for i in r["Items"]]
