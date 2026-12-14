"""API REST de Baquiano (todo lo que no es conversacion con el agente)."""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import date, datetime

import boto3

from baquiano import config
from baquiano.domain.estados import Estado, TransicionInvalida
from baquiano.handlers.http import correo, cuerpo, respuesta, ruta, usuario
from baquiano.repo import dynamo
from baquiano.services import documentos, pdf, recordatorios, voz

log = logging.getLogger()
log.setLevel(logging.INFO)

_lambda = None


def _lambda_cliente():
    global _lambda
    if _lambda is None:
        _lambda = boto3.client("lambda", region_name=config.REGION)
    return _lambda


def handler(evento, _contexto):
    metodo, recurso, params = ruta(evento)
    try:
        # Rutas publicas
        if (metodo, recurso) == ("GET", "/impacto"):
            return respuesta(200, {"metricas": dynamo.metricas()})
        if (metodo, recurso) == ("GET", "/tramites"):
            fichas = dynamo.listar_fichas()
            return respuesta(200, {"tramites": [
                {"id": f["id"], "nombre": f["nombre"], "entidad": f["entidad"], "porVerificar": f.get("porVerificar", True)}
                for f in fichas
            ]})
        if (metodo, recurso) == ("POST", "/voz"):
            datos = cuerpo(evento)
            return respuesta(200, {"url": voz.audio_url(str(datos.get("texto", "")), datos.get("idioma", "es-US"))})

        user_id = usuario(evento)
        if not user_id:
            return respuesta(401, {"error": "Necesitas iniciar sesion"})
        repo = dynamo.Repo(user_id)

        if (metodo, recurso) == ("GET", "/perfil"):
            return respuesta(200, repo.perfil())
        if (metodo, recurso) == ("PUT", "/perfil"):
            datos = cuerpo(evento)
            permitidos = {"baja-vision", "auditiva", "motriz", "lectura-facil", "voz"}
            acc = [a for a in datos.get("accesibilidad", []) if a in permitidos]
            idioma = datos.get("idioma") if datos.get("idioma") in {"es", "en", "pt", "fr", "ht"} else "es"
            repo.guardar_perfil(idioma, acc, correo(evento))
            return respuesta(200, {"ok": True})
        if (metodo, recurso) == ("GET", "/expedientes"):
            return respuesta(200, {"expedientes": [_publico(e) for e in repo.listar_expedientes()]})
        if (metodo, recurso) == ("GET", "/expedientes/{expId}"):
            return respuesta(200, _publico(repo.obtener_expediente(params["expId"])))
        if (metodo, recurso) == ("POST", "/expedientes/{expId}/documentos"):
            # "libre" es el espacio para capturas de pantalla sin expediente (guia de pagina).
            if params["expId"] != LIBRE:
                repo.obtener_expediente(params["expId"])
            datos = cuerpo(evento)
            return respuesta(200, documentos.post_prefirmado(user_id, params["expId"], str(datos.get("tipo", ""))))
        if (metodo, recurso) == ("POST", "/expedientes/{expId}/revisiones"):
            return _iniciar_revision(repo, user_id, params["expId"], cuerpo(evento))
        if (metodo, recurso) == ("GET", "/expedientes/{expId}/revisiones/{docId}"):
            return respuesta(200, _publico(repo.obtener_revision(params["expId"], params["docId"])))
        if (metodo, recurso) == ("POST", "/expedientes/{expId}/confirmaciones"):
            return _confirmar(repo, user_id, params["expId"], cuerpo(evento), correo(evento))
        if (metodo, recurso) == ("DELETE", "/me"):
            recordatorios.borrar_de_usuario(repo.nombres_recordatorios())
            archivos = documentos.borrar_prefijos_usuario(user_id)
            registros = repo.borrar_todo()
            return respuesta(200, {"borrados": {"registros": registros, "archivos": archivos}})
        return respuesta(404, {"error": "Ruta no encontrada"})
    except dynamo.NoEncontrado:
        return respuesta(404, {"error": "No encontrado"})
    except (ValueError, TransicionInvalida) as e:
        return respuesta(400, {"error": str(e)})
    except PermissionError:
        return respuesta(403, {"error": "No autorizado"})
    except Exception:
        log.exception("Error inesperado en api")
        return respuesta(500, {"error": "Error interno. Intenta de nuevo."})


def _publico(item: dict) -> dict:
    return {k: v for k, v in item.items() if k not in ("pk", "sk", "gsi1pk", "gsi1sk", "expiraEn")}


LIBRE = "libre"


def _iniciar_revision(repo: dynamo.Repo, user_id: str, exp_id: str, datos: dict):
    llave = str(datos.get("llave", ""))
    modo = datos.get("modo", "requisito")
    if modo not in ("requisito", "guia"):
        raise ValueError("modo invalido")
    if exp_id == LIBRE and modo != "guia":
        raise ValueError("Sin expediente solo se pueden revisar capturas de pantalla")
    exp = repo.obtener_expediente(exp_id) if exp_id != LIBRE else {}
    if not llave.startswith(f"uploads/{user_id}/{exp_id}/"):
        raise PermissionError()
    req_id = datos.get("reqId")
    if modo == "requisito":
        ficha = dynamo.ficha_tramite(exp["tramiteId"]) or {}
        if not any(r["id"] == req_id for r in ficha.get("requisitos", [])):
            raise ValueError("Requisito no existe en la ficha")
    doc_id = uuid.uuid4().hex[:10]
    repo.guardar_revision(exp_id, doc_id, {"estado": "PROCESANDO", "modo": modo, "reqId": req_id or ""})
    _lambda_cliente().invoke(
        FunctionName=config.REVISOR_FN_NAME,
        InvocationType="Event",
        Payload=json.dumps({"userId": user_id, "expId": exp_id, "docId": doc_id, "llave": llave, "modo": modo, "reqId": req_id}).encode(),
    )
    return respuesta(202, {"docId": doc_id, "estado": "PROCESANDO"})


def _confirmar(repo: dynamo.Repo, user_id: str, exp_id: str, datos: dict, email: str | None):
    prop_id = str(datos.get("propId", ""))
    propuesta = repo.obtener_propuesta(prop_id)
    if propuesta["expId"] != exp_id:
        raise PermissionError()
    if propuesta["accion"] == "recordatorio":
        recordatorios.hora_bogota_futura(datetime.fromisoformat(propuesta["datos"]["fechaHora"]))
    prop = repo.tomar_propuesta(prop_id)
    accion = prop["accion"]
    exp = repo.obtener_expediente(exp_id)

    if accion == "recordatorio":
        cuando = recordatorios.hora_bogota_futura(datetime.fromisoformat(prop["datos"]["fechaHora"]))
        perfil = repo.perfil()
        destino = email or perfil.get("correo")
        if email and perfil.get("correo") != email:
            repo.guardar_perfil(perfil.get("idioma", "es"), perfil.get("accesibilidad", []), email)
        nombre = recordatorios.programar(user_id, exp_id, cuando, prop["datos"]["motivo"])
        repo.registrar_recordatorio(exp_id, nombre, cuando.isoformat())
        repo.registrar_evento(exp_id, "recordatorio", {"cuando": cuando.isoformat()})
        ics = recordatorios.ics(f"Baquiano: {exp['nombreTramite']}", cuando, prop["datos"]["motivo"])
        return respuesta(200, {"ok": True, "ics": ics, "correoConfigurado": bool(config.REMITENTE and destino)})

    if accion == "kit":
        ficha = dynamo.ficha_tramite(exp["tramiteId"]) or {}
        datos_pdf = pdf.kit_ventanilla(ficha, exp.get("requisitos", []), date.today())
        llave = documentos.guardar_pdf(user_id, exp_id, "kit-ventanilla", datos_pdf)
        if exp["estado"] in (Estado.PREPARANDO.value, Estado.DIAGNOSTICO.value):
            try:
                if exp["estado"] == Estado.DIAGNOSTICO.value:
                    repo.cambiar_estado(exp_id, exp["tramiteId"], Estado.PREPARANDO)
                repo.cambiar_estado(exp_id, exp["tramiteId"], Estado.LISTO)
            except TransicionInvalida:
                pass
        return respuesta(200, {"ok": True, "url": documentos.url_descarga(llave, user_id)})

    if accion == "peticion":
        personales = datos.get("datosPersonales") or {}
        requeridos = ("nombre", "cedula", "ciudad")
        if any(not str(personales.get(k, "")).strip() for k in requeridos):
            raise ValueError("Faltan nombre, cedula o ciudad")
        limpios = {k: str(v)[:150] for k, v in personales.items()}
        limpios.setdefault("entidad", prop["datos"].get("entidad", ""))
        datos_pdf = pdf.derecho_peticion(prop["datos"]["cuerpo"], limpios, date.today())
        llave = documentos.guardar_pdf(user_id, exp_id, "derecho-peticion", datos_pdf)
        repo.registrar_evento(exp_id, "peticion", {"generada": True})
        return respuesta(200, {"ok": True, "url": documentos.url_descarga(llave, user_id)})

    if accion == "cierre":
        repo.cambiar_estado(exp_id, exp["tramiteId"], Estado.CERRADO)
        repo.expirar_hijos(exp_id)
        return respuesta(200, {"ok": True})

    raise ValueError("Accion desconocida")
