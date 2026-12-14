"""Recordatorios con EventBridge Scheduler.

Cada recordatorio es un evento unico (at) en hora de Bogota que se borra solo
al ejecutarse. El evento solo lleva ids: nunca datos personales.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import boto3

from baquiano import config

_cliente = None
_BOGOTA = ZoneInfo("America/Bogota")


def hora_bogota_futura(cuando: datetime) -> datetime:
    """Normaliza una fecha a hora local de Bogota y rechaza horas vencidas."""
    local = cuando.replace(tzinfo=_BOGOTA) if cuando.tzinfo is None else cuando.astimezone(_BOGOTA)
    if local <= datetime.now(_BOGOTA):
        raise ValueError("La fecha y hora del aviso debe estar en el futuro, según la hora de Bogotá.")
    return local.replace(tzinfo=None)


def scheduler():
    global _cliente
    if _cliente is None:
        _cliente = boto3.client("scheduler", region_name=config.REGION)
    return _cliente


def programar(user_id: str, exp_id: str, cuando: datetime, motivo: str) -> str:
    """`cuando` es una hora local de Bogota sin zona."""
    cuando = hora_bogota_futura(cuando)
    nombre = f"rec-{exp_id}-{uuid.uuid4().hex[:8]}"
    motivo_limpio = re.sub(r"[^\w\s,.:;()\-áéíóúñÁÉÍÓÚÑ]", "", motivo)[:120]
    scheduler().create_schedule(
        Name=nombre,
        GroupName=config.SCHEDULER_GRUPO,
        ScheduleExpression=f"at({cuando.strftime('%Y-%m-%dT%H:%M:%S')})",
        ScheduleExpressionTimezone="America/Bogota",
        FlexibleTimeWindow={"Mode": "OFF"},
        ActionAfterCompletion="DELETE",
        Target={
            "Arn": config.RECORDATORIO_FN_ARN,
            "RoleArn": config.SCHEDULER_ROL_ARN,
            "Input": json.dumps({"userId": user_id, "expId": exp_id, "motivo": motivo_limpio}),
        },
    )
    return nombre


def borrar_de_usuario(nombres: list[str]) -> None:
    for n in nombres:
        try:
            scheduler().delete_schedule(Name=n, GroupName=config.SCHEDULER_GRUPO)
        except scheduler().exceptions.ResourceNotFoundException:
            pass


def ics(titulo: str, inicio: datetime, descripcion: str) -> str:
    """Archivo .ics para agregar la cita o el plazo a cualquier calendario (hora de Bogota, UTC-5)."""
    uid = f"{uuid.uuid4().hex}@baquiano"
    inicio_utc = inicio.replace(tzinfo=None)
    # Bogota no tiene horario de verano: UTC-5 fijo.
    from datetime import timedelta

    utc = inicio_utc + timedelta(hours=5)
    fmt = "%Y%m%dT%H%M%SZ"
    return "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Baquiano//ES",
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{datetime.utcnow().strftime(fmt)}",
            f"DTSTART:{utc.strftime(fmt)}",
            f"DTEND:{(utc + timedelta(minutes=30)).strftime(fmt)}",
            f"SUMMARY:{titulo[:80]}",
            f"DESCRIPTION:{descripcion[:300]}",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )
