from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from baquiano.services import recordatorios


_BOGOTA = ZoneInfo("America/Bogota")


def test_programar_rechaza_hora_pasada_sin_crear_schedule(monkeypatch):
    class Scheduler:
        llamadas = 0

        def create_schedule(self, **_):
            self.llamadas += 1

    scheduler = Scheduler()
    monkeypatch.setattr(recordatorios, "_cliente", scheduler)
    pasada = datetime.now(_BOGOTA) - timedelta(minutes=1)

    with pytest.raises(ValueError, match="futuro"):
        recordatorios.programar("usuario", "exp", pasada, "aviso")

    assert scheduler.llamadas == 0


def test_programar_normaliza_a_hora_bogota(monkeypatch):
    class Scheduler:
        argumentos = None

        def create_schedule(self, **kwargs):
            self.argumentos = kwargs

    scheduler = Scheduler()
    monkeypatch.setattr(recordatorios, "_cliente", scheduler)
    hora_local = datetime.now(_BOGOTA).replace(second=0, microsecond=0) + timedelta(days=1)

    recordatorios.programar("usuario", "exp", hora_local.astimezone(timezone.utc), "aviso")

    assert scheduler.argumentos["ScheduleExpression"] == f"at({hora_local.strftime('%Y-%m-%dT%H:%M:%S')})"
    assert scheduler.argumentos["ScheduleExpressionTimezone"] == "America/Bogota"
