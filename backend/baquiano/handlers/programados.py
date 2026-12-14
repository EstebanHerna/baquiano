"""Trabajos programados: recordatorios (EventBridge Scheduler) y barrido diario de inactivos."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from baquiano import config
from baquiano.domain.estados import Estado, TransicionInvalida
from baquiano.repo import dynamo
from baquiano.services import correo

log = logging.getLogger()
log.setLevel(logging.INFO)


def recordatorio(evento, _contexto):
    user_id, exp_id = evento["userId"], evento["expId"]
    repo = dynamo.Repo(user_id)
    try:
        exp = repo.obtener_expediente(exp_id)
    except dynamo.NoEncontrado:
        return {"ok": False, "motivo": "expediente borrado"}
    motivo = evento.get("motivo") or "tienes un paso pendiente"
    limite = exp.get("fechaLimite")
    if exp["estado"] == Estado.RADICADO.value and limite and date.fromisoformat(limite) < date.today():
        try:
            repo.cambiar_estado(exp_id, exp["tramiteId"], Estado.PLAZO_VENCIDO)
            motivo = "el plazo legal de respuesta ya vencio y te puedo ayudar con el siguiente paso"
        except TransicionInvalida:
            pass
    enviado = correo.aviso(repo.perfil().get("correo", ""), motivo)
    if enviado:
        repo.registrar_evento(exp_id, "aviso_enviado", {"motivo": motivo})
    else:
        log.warning("Recordatorio ejecutado sin envío: correo no configurado")
    return {"ok": True, "correoEnviado": enviado}


def barrido(_evento, _contexto):
    corte = (datetime.now(timezone.utc) - timedelta(days=config.DIAS_INACTIVIDAD)).isoformat(timespec="seconds")
    marcados = 0
    for item in dynamo.expedientes_inactivos(corte):
        user_id = item["pk"].removeprefix("USER#")
        repo = dynamo.Repo(user_id)
        try:
            repo.cambiar_estado(item["expId"], item["tramiteId"], Estado.INACTIVO)
        except TransicionInvalida:
            continue
        correo.aviso(repo.perfil().get("correo", ""), f"tu tramite '{item['nombreTramite']}' esta esperando; retomemos donde quedamos")
        marcados += 1
    log.info("Expedientes marcados como inactivos: %s", marcados)
    return {"marcados": marcados}
