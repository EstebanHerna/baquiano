"""Herramientas del agente.

Se construyen por peticion con el contexto del usuario (id del token, expediente
abierto), asi el modelo nunca decide sobre de quien son los datos. Las acciones
con efecto no se ejecutan: crean una propuesta que la persona confirma en
pantalla (POST /expedientes/{id}/confirmaciones).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time as dtime
from typing import Any

from strands import tool

from baquiano import config
from baquiano.domain.dominios import DominioNoOficial, es_oficial
from baquiano.domain.estados import Estado, TransicionInvalida
from baquiano.domain.plazos import PLAZOS_LEY_1755, plazo_peticion, restar_dias_habiles
from baquiano.repo import dynamo
from baquiano.services import bedrock, paginas, recordatorios


@dataclass
class Contexto:
    user_id: str | None
    exp_id: str | None = None
    llamadas: int = 0
    propuestas: list[dict[str, Any]] = field(default_factory=list)
    expediente_creado: str | None = None

    @property
    def invitado(self) -> bool:
        return self.user_id is None

    def repo(self) -> dynamo.Repo:
        if self.invitado:
            raise PermissionError("invitado")
        return dynamo.Repo(self.user_id)


def _normalizar(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def buscar_en_catalogo(consulta: str, fichas: list[dict]) -> list[dict]:
    palabras = set(re.findall(r"\w+", _normalizar(consulta)))
    puntuadas = []
    for f in fichas:
        texto = _normalizar(" ".join([f.get("nombre", ""), " ".join(f.get("palabrasClave", []))]))
        puntaje = sum(1 for p in palabras if len(p) > 2 and p in texto)
        puntaje += sum(3 for kw in f.get("palabrasClave", []) if _normalizar(kw) in _normalizar(consulta))
        if puntaje:
            puntuadas.append((puntaje, f))
    puntuadas.sort(key=lambda x: -x[0])
    return [f for _, f in puntuadas[:3]]


def construir(ctx: Contexto, con_enlace: bool = False) -> list:
    def _turno() -> str | None:
        ctx.llamadas += 1
        if ctx.llamadas > config.MAX_HERRAMIENTAS_POR_TURNO:
            return "Limite de pasos de este turno alcanzado. Responde a la persona con lo que ya tienes."
        return None

    def _requiere_cuenta() -> str | None:
        if ctx.invitado:
            return "Para guardar el avance la persona debe crear una cuenta o entrar con su correo. Invitala a hacerlo."
        if not ctx.exp_id:
            return "No hay expediente abierto. Primero abre uno con abrir_expediente."
        return None

    @tool
    def buscar_tramite(consulta: str) -> dict:
        """Busca en el catalogo oficial el tramite que la persona necesita.

        Args:
            consulta: lo que la persona quiere lograr, en sus palabras.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        resultados = buscar_en_catalogo(consulta, dynamo.listar_fichas())
        if not resultados:
            return {"resultados": [], "aviso": "No esta en el catalogo. Remite a la entidad o a la Linea 195."}
        mejor = resultados[0]
        campos = ("id", "nombre", "entidad", "resumenLecturaFacil", "pasos", "requisitos", "costo", "canales",
                  "presencial", "tiempoRespuesta", "normas", "porVerificar")
        return {
            "fichaMasProbable": {k: mejor.get(k) for k in campos},
            "otrasOpciones": [{"id": f["id"], "nombre": f["nombre"]} for f in resultados[1:]],
            "instruccion": "Explica a la persona este tramite con los datos de la ficha (pasos, requisitos, costo, "
                           "canales). Si no es lo que busca, ofrece las otras opciones.",
        }

    @tool
    def abrir_expediente(tramite_id: str) -> dict:
        """Abre un expediente nuevo para guardar el avance de un tramite del catalogo.

        Args:
            tramite_id: id de la ficha devuelto por buscar_tramite.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if ctx.invitado:
            return {"aviso": _requiere_cuenta()}
        ficha = dynamo.ficha_tramite(tramite_id)
        if not ficha:
            return {"error": "Tramite no encontrado en el catalogo"}
        exp = ctx.repo().crear_expediente(tramite_id, ficha["nombre"])
        for r in ficha.get("requisitos", []):
            ctx.repo().actualizar_requisito(exp["expId"], r["id"], "PENDIENTE", descripcion=r["descripcion"])
        ctx.exp_id = exp["expId"]
        ctx.expediente_creado = exp["expId"]
        return {"expId": exp["expId"], "estado": exp["estado"], "requisitos": len(ficha.get("requisitos", []))}

    @tool
    def ver_expediente() -> dict:
        """Lee el expediente abierto: estado, requisitos, fechas y resumen."""
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        exp = ctx.repo().obtener_expediente(ctx.exp_id)
        exp.pop("eventos", None)
        for k in ("pk", "sk", "gsi1pk", "gsi1sk"):
            exp.pop(k, None)
        return exp

    @tool
    def avanzar_estado(nuevo_estado: str) -> dict:
        """Mueve el expediente a PREPARANDO, LISTO o RESPONDIDO cuando corresponda.

        Args:
            nuevo_estado: PREPARANDO, LISTO o RESPONDIDO.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        if nuevo_estado not in {"PREPARANDO", "LISTO", "RESPONDIDO"}:
            return {"error": "Ese cambio requiere confirmacion de la persona"}
        exp = ctx.repo().obtener_expediente(ctx.exp_id)
        try:
            ctx.repo().cambiar_estado(ctx.exp_id, exp["tramiteId"], nuevo_estado)
        except TransicionInvalida as e:
            return {"error": str(e)}
        return {"estado": nuevo_estado}

    @tool
    def marcar_requisito(requisito_id: str, estado: str, motivo: str = "") -> dict:
        """Marca un requisito que es un dato (no un documento) como PENDIENTE o VALIDO.

        Args:
            requisito_id: id del requisito en la ficha.
            estado: PENDIENTE o VALIDO.
            motivo: explicacion corta.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        if estado not in {"PENDIENTE", "VALIDO"}:
            return {"error": "Estado invalido"}
        exp = ctx.repo().obtener_expediente(ctx.exp_id)
        ficha = dynamo.ficha_tramite(exp["tramiteId"]) or {}
        req = next((r for r in ficha.get("requisitos", []) if r["id"] == requisito_id), None)
        if not req:
            return {"error": "Requisito no existe en la ficha"}
        if req["tipoDocumento"] != "dato" and estado == "VALIDO":
            return {"aviso": "Los documentos se validan con una foto en el revisor, no por chat."}
        ctx.repo().actualizar_requisito(ctx.exp_id, requisito_id, estado, motivo, req["descripcion"])
        return {"ok": True}

    @tool
    def guiar_pagina(url: str) -> dict:
        """Explica paso a paso como usar una pagina oficial del gobierno a partir de su enlace.

        Args:
            url: enlace https que la persona pego.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if not es_oficial(url):
            return {"alerta": "Ese enlace NO pertenece a un dominio oficial del Estado. No ingreses datos ahi."}
        llave = "PAG#" + hashlib.sha256(url.strip().encode()).hexdigest()
        if (guardada := dynamo.cache_get(llave)):
            return guardada
        try:
            pagina = paginas.leer_pagina(url)
        except DominioNoOficial as e:
            return {"alerta": str(e)}
        except paginas.NoLegible as e:
            return {"aviso": f"{e}. Pide a la persona una captura de pantalla de la pagina."}
        guia = bedrock.texto(
            prompt=(
                "Convierte esta pagina oficial en una guia de maximo 7 pasos numerados para una persona "
                "con poca experiencia digital. Usa referencias visuales a botones y enlaces que aparecen. "
                "Senala con 'Aqui te pediran datos personales' los pasos con formularios. No inventes pasos.\n\n"
                f"TEXTO:\n{pagina['texto']}\n\nELEMENTOS INTERACTIVOS:\n{pagina['interactivos']}"
            ),
            sistema="Eres un guia de paginas web del gobierno colombiano. Respondes en espanol sencillo.",
            max_tokens=700,
        )
        resultado = {"url": pagina["url"], "oficial": True, "guia": guia}
        dynamo.cache_put(llave, resultado, horas=24)
        return resultado

    @tool
    def calcular_plazo(fecha_radicado: str, tipo: str = "general") -> dict:
        """Calcula la fecha limite legal de respuesta en dias habiles con festivos de Colombia.

        Args:
            fecha_radicado: fecha AAAA-MM-DD en que se radico.
            tipo: general (15 dias), documentos (10) o consulta (30).
        """
        if (lim := _turno()):
            return {"aviso": lim}
        try:
            d = date.fromisoformat(fecha_radicado)
            limite = plazo_peticion(d, tipo)
        except ValueError as e:
            return {"error": str(e)}
        return {"fechaLimite": limite.isoformat(), "diasHabiles": PLAZOS_LEY_1755[tipo], "norma": "Ley 1755 de 2015, art. 14"}

    @tool
    def registrar_radicado(numero_radicado: str, fecha_radicado: str, tipo: str = "general") -> dict:
        """Guarda el numero de radicado, calcula el plazo y propone un aviso dos dias habiles antes.

        Args:
            numero_radicado: numero que entrego la entidad.
            fecha_radicado: AAAA-MM-DD.
            tipo: general, documentos o consulta.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        try:
            d = date.fromisoformat(fecha_radicado)
            limite = plazo_peticion(d, tipo)
        except ValueError as e:
            return {"error": str(e)}
        repo = ctx.repo()
        exp = repo.obtener_expediente(ctx.exp_id)
        repo.actualizar_campos(ctx.exp_id, {
            "numeroRadicado": re.sub(r"[^\w\-/]", "", numero_radicado)[:40],
            "fechaRadicado": d.isoformat(), "fechaLimite": limite.isoformat(), "tipoPeticion": tipo,
        })
        try:
            repo.cambiar_estado(ctx.exp_id, exp["tramiteId"], Estado.RADICADO)
        except TransicionInvalida as e:
            return {"error": str(e)}
        aviso = datetime.combine(restar_dias_habiles(limite, 2), dtime(8, 0))
        try:
            aviso = recordatorios.hora_bogota_futura(aviso)
        except ValueError:
            return {
                "fechaLimite": limite.isoformat(),
                "aviso": "El plazo está muy cerca para programar un aviso dos días hábiles antes. Puedes elegir otra fecha futura.",
            }
        _proponer("recordatorio", {"fechaHora": aviso.isoformat(), "motivo": "Se acerca el plazo de respuesta"},
                  f"Te aviso el {aviso.date().isoformat()} a las 8:00, dos dias habiles antes del plazo.")
        return {"fechaLimite": limite.isoformat(), "propuesta": "recordatorio"}

    def _proponer(accion: str, datos: dict, resumen: str) -> str:
        prop_id = ctx.repo().crear_propuesta(ctx.exp_id, accion, datos, resumen)
        ctx.propuestas.append({"propId": prop_id, "accion": accion, "resumen": resumen})
        return prop_id

    @tool
    def proponer_recordatorio(fecha_hora: str, motivo: str) -> dict:
        """Propone un recordatorio por correo; la persona lo confirma en pantalla.

        Args:
            fecha_hora: AAAA-MM-DDTHH:MM en hora de Bogota.
            motivo: texto corto sin datos personales.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        try:
            cuando = recordatorios.hora_bogota_futura(datetime.fromisoformat(fecha_hora))
        except ValueError:
            return {"error": "La fecha debe tener formato válido y ser futura según la hora de Bogotá."}
        prop = _proponer("recordatorio", {"fechaHora": cuando.isoformat(), "motivo": motivo[:120]},
                         f"Recordatorio el {cuando.strftime('%Y-%m-%d a las %H:%M')}: {motivo[:120]}")
        return {"propuesta": prop, "requiereConfirmacion": True}

    @tool
    def proponer_kit() -> dict:
        """Propone generar el kit de ventanilla en PDF (documentos, canal y hoja para el funcionario)."""
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        prop = _proponer("kit", {}, "Generar tu kit de ventanilla en PDF para imprimir o mostrar.")
        return {"propuesta": prop, "requiereConfirmacion": True}

    @tool
    def proponer_peticion(entidad: str, que_pide: str, razones: str) -> dict:
        """Redacta un derecho de peticion con marcadores; los datos personales se completan en un formulario.

        Args:
            entidad: entidad destinataria.
            que_pide: lo que la persona solicita.
            razones: hechos y razones, sin datos personales.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        cuerpo = bedrock.texto(
            prompt=(
                "Redacta un derecho de peticion respetuoso y breve (maximo 250 palabras) con esta estructura: "
                "destinatario, referencia, hechos numerados, peticion, fundamento (articulo 23 de la Constitucion "
                "y Ley 1755 de 2015), direccion para notificaciones y firma. Usa EXACTAMENTE estos marcadores para "
                "los datos de la persona y no inventes ninguno: {NOMBRE}, {CEDULA}, {DIRECCION}, {CORREO}, "
                "{TELEFONO}, {ENTIDAD}, {CIUDAD}.\n\n"
                f"Entidad: {entidad}\nQue pide: {que_pide}\nRazones: {razones}"
            ),
            sistema="Redactas documentos ciudadanos en espanol claro. No das asesoria legal sobre el caso.",
            max_tokens=700,
        )
        prop = _proponer("peticion", {"cuerpo": cuerpo, "entidad": entidad[:120]},
                         "Revisa el borrador, completa tus datos en el formulario y descarga el PDF.")
        return {"propuesta": prop, "borrador": cuerpo, "requiereConfirmacion": True}

    @tool
    def proponer_cierre(resultado: str) -> dict:
        """Propone cerrar el expediente cuando el tramite termino.

        Args:
            resultado: que logro la persona, en una frase.
        """
        if (lim := _turno()):
            return {"aviso": lim}
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        prop = _proponer("cierre", {"resultado": resultado[:200]}, f"Cerrar el expediente: {resultado[:200]}")
        return {"propuesta": prop, "requiereConfirmacion": True}

    @tool
    def guardar_resumen(resumen: str) -> dict:
        """Guarda un resumen corto del caso para retomarlo en la proxima visita. Sin datos personales.

        Args:
            resumen: maximo 600 caracteres.
        """
        if (falta := _requiere_cuenta()):
            return {"aviso": falta}
        ctx.repo().actualizar_campos(ctx.exp_id, {"resumen": resumen[:600]})
        return {"ok": True}

    comunes = [buscar_tramite, calcular_plazo]
    if con_enlace:
        # La guia de pagina solo existe en el turno en que la persona comparte un enlace.
        comunes.append(guiar_pagina)
    if ctx.invitado:
        return comunes
    return comunes + [
        abrir_expediente, ver_expediente, avanzar_estado, marcar_requisito, registrar_radicado,
        proponer_recordatorio, proponer_kit, proponer_peticion, proponer_cierre, guardar_resumen,
    ]
