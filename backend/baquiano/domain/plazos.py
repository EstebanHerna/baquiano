"""Plazos legales en dias habiles con festivos de Colombia.

Se calcula sin modelo: un plazo legal no puede depender de lo que "crea" un LLM.
Ley 1755 de 2015, art. 14: 15 dias habiles como regla general, 10 para
solicitudes de documentos e informacion y 30 para consultas.
"""

from datetime import date, timedelta

import holidays

PLAZOS_LEY_1755 = {
    "general": 15,
    "documentos": 10,
    "consulta": 30,
}

_festivos_cache: dict[int, holidays.HolidayBase] = {}


def _festivos(anio: int) -> holidays.HolidayBase:
    if anio not in _festivos_cache:
        _festivos_cache[anio] = holidays.country_holidays("CO", years=[anio, anio + 1])
    return _festivos_cache[anio]


def es_habil(dia: date) -> bool:
    return dia.weekday() < 5 and dia not in _festivos(dia.year)


def sumar_dias_habiles(inicio: date, dias: int) -> date:
    """Fecha limite contando `dias` habiles despues de `inicio` (el dia de radicado no cuenta)."""
    if dias < 0:
        raise ValueError("dias debe ser positivo")
    actual = inicio
    restantes = dias
    while restantes > 0:
        actual += timedelta(days=1)
        if es_habil(actual):
            restantes -= 1
    return actual


def plazo_peticion(radicado: date, tipo: str = "general") -> date:
    if tipo not in PLAZOS_LEY_1755:
        raise ValueError(f"Tipo de peticion desconocido: {tipo}")
    return sumar_dias_habiles(radicado, PLAZOS_LEY_1755[tipo])


def restar_dias_habiles(fecha: date, dias: int) -> date:
    actual = fecha
    restantes = dias
    while restantes > 0:
        actual -= timedelta(days=1)
        if es_habil(actual):
            restantes -= 1
    return actual
