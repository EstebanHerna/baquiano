"""POST /chat (con cuenta) y POST /chat/invitado (sin cuenta, sin guardar nada)."""

from __future__ import annotations

import hashlib
import logging

from botocore.exceptions import ClientError

from baquiano import config
from baquiano.agent import agente
from baquiano.handlers.http import cuerpo, fijar_origen, respuesta, usuario
from baquiano.repo import dynamo

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(evento, _contexto):
    fijar_origen(evento)
    try:
        datos = cuerpo(evento)
    except ValueError as e:
        return respuesta(400, {"error": str(e)})

    mensaje = str(datos.get("mensaje", "")).strip()
    if not mensaje or len(mensaje) > 2000:
        return respuesta(400, {"error": "El mensaje debe tener entre 1 y 2000 caracteres"})
    historial = datos.get("historial") or []
    if not isinstance(historial, list):
        return respuesta(400, {"error": "historial invalido"})

    user_id = usuario(evento)
    exp_id = datos.get("expId") if user_id else None
    try:
        if user_id:
            dynamo.Repo(user_id).consumir_cuota(config.CUOTA_DIARIA)
        else:
            ip = (evento.get("requestContext") or {}).get("identity", {}).get("sourceIp", "anon")
            dynamo.Repo("INV-" + hashlib.sha256(ip.encode()).hexdigest()[:16]).consumir_cuota(config.CUOTA_DIARIA_INVITADO)
    except dynamo.ErrorCuota:
        return respuesta(429, {"error": "Llegaste al limite de mensajes de hoy. Vuelve manana o llama a la entidad."})

    try:
        resultado = agente.turno(user_id, exp_id, mensaje, historial)
        return respuesta(200, resultado)
    except dynamo.NoEncontrado:
        return respuesta(404, {"error": "Expediente no encontrado"})
    except ClientError as e:
        codigo = e.response["Error"]["Code"]
        log.error("Error de AWS en chat: %s", codigo)
        if codigo in ("ThrottlingException", "ServiceUnavailableException"):
            return respuesta(503, {"error": "Hay mucha demanda en este momento. Intenta de nuevo en un minuto."})
        return respuesta(502, {"error": "No pude responder ahora. Tu avance esta guardado; intenta de nuevo."})
    except Exception:
        log.exception("Error inesperado en chat")
        return respuesta(500, {"error": "No pude responder ahora. Tu avance esta guardado; intenta de nuevo."})
