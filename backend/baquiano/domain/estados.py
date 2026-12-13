"""Maquina de estados del expediente.

El expediente solo puede moverse por transiciones validas. DynamoDB aplica la
misma regla con una condicion sobre el estado actual, asi que dos pestanas
abiertas no pueden dejar el expediente en un estado imposible.
"""

from enum import Enum


class Estado(str, Enum):
    DIAGNOSTICO = "DIAGNOSTICO"
    PREPARANDO = "PREPARANDO"
    LISTO = "LISTO"
    RADICADO = "RADICADO"
    RESPONDIDO = "RESPONDIDO"
    CERRADO = "CERRADO"
    INACTIVO = "INACTIVO"
    PLAZO_VENCIDO = "PLAZO_VENCIDO"


TRANSICIONES: dict[Estado, set[Estado]] = {
    Estado.DIAGNOSTICO: {Estado.PREPARANDO, Estado.CERRADO, Estado.INACTIVO},
    Estado.PREPARANDO: {Estado.LISTO, Estado.CERRADO, Estado.INACTIVO},
    Estado.LISTO: {Estado.RADICADO, Estado.PREPARANDO, Estado.CERRADO, Estado.INACTIVO},
    Estado.RADICADO: {Estado.RESPONDIDO, Estado.PLAZO_VENCIDO, Estado.CERRADO},
    Estado.PLAZO_VENCIDO: {Estado.RADICADO, Estado.RESPONDIDO, Estado.CERRADO},
    Estado.RESPONDIDO: {Estado.CERRADO, Estado.PREPARANDO},
    Estado.INACTIVO: {Estado.DIAGNOSTICO, Estado.PREPARANDO, Estado.LISTO, Estado.CERRADO},
    Estado.CERRADO: set(),
}


class TransicionInvalida(ValueError):
    pass


def validar_transicion(actual: Estado | str, nuevo: Estado | str) -> Estado:
    actual_e = Estado(actual)
    nuevo_e = Estado(nuevo)
    if nuevo_e not in TRANSICIONES[actual_e]:
        raise TransicionInvalida(f"No se puede pasar de {actual_e.value} a {nuevo_e.value}")
    return nuevo_e


def origenes_validos(nuevo: Estado | str) -> list[str]:
    """Estados desde los que se puede llegar a `nuevo` (para la condicion en DynamoDB)."""
    nuevo_e = Estado(nuevo)
    return sorted(e.value for e, destinos in TRANSICIONES.items() if nuevo_e in destinos)


METRICA_POR_ESTADO: dict[Estado, str] = {
    Estado.DIAGNOSTICO: "iniciados",
    Estado.RADICADO: "radicados",
    Estado.CERRADO: "completados",
    Estado.INACTIVO: "inactivos",
    Estado.PLAZO_VENCIDO: "plazos_vencidos",
}
