"""Bedrock Guardrails aplicado de forma independiente.

El Guardrail es un recurso y vive en us-east-2 (region del proyecto). Como el
modelo se invoca en us-east-1, no se adjunta a la llamada: se aplica con
ApplyGuardrail sobre la entrada del usuario y sobre la salida del agente.
"""

from __future__ import annotations

from dataclasses import dataclass

import boto3

from baquiano import config

_cliente = None


def _bedrock():
    global _cliente
    if _cliente is None:
        _cliente = boto3.client("bedrock-runtime", region_name=config.REGION)
    return _cliente


@dataclass
class Resultado:
    texto: str
    bloqueado: bool
    anonimizado: bool


MENSAJE_BLOQUEO = (
    "No puedo ayudar con eso. Puedo orientarte sobre trámites, documentos y plazos. "
    "Nunca compartas contraseñas ni números de cuenta."
)


def aplicar(texto: str, fuente: str) -> Resultado:
    """fuente: 'INPUT' (lo que escribe la persona) u 'OUTPUT' (lo que responde el agente)."""
    if not config.GUARDRAIL_ID or not texto.strip():
        return Resultado(texto=texto, bloqueado=False, anonimizado=False)
    r = _bedrock().apply_guardrail(
        guardrailIdentifier=config.GUARDRAIL_ID,
        guardrailVersion=config.GUARDRAIL_VERSION,
        source=fuente,
        content=[{"text": {"text": texto}}],
    )
    if r.get("action") != "GUARDRAIL_INTERVENED":
        return Resultado(texto=texto, bloqueado=False, anonimizado=False)

    salidas = r.get("outputs") or []
    nuevo = salidas[0]["text"] if salidas else ""
    bloqueado = _hubo_bloqueo(r.get("assessments") or [])
    if bloqueado:
        return Resultado(texto=MENSAJE_BLOQUEO, bloqueado=True, anonimizado=False)
    if fuente == "OUTPUT":
        # En la salida solo importa bloquear. Anonimizar aqui borra datos publicos utiles
        # (Linea 195, direcciones de oficinas, nombres de entidades); los datos personales
        # ya se anonimizaron en la entrada y el modelo nunca los recibe.
        return Resultado(texto=texto, bloqueado=False, anonimizado=False)
    return Resultado(texto=nuevo or texto, bloqueado=False, anonimizado=True)


def _hubo_bloqueo(evaluaciones: list[dict]) -> bool:
    for ev in evaluaciones:
        for politica in ("topicPolicy", "contentPolicy", "wordPolicy"):
            for grupo in (ev.get(politica) or {}).values():
                if isinstance(grupo, list) and any(x.get("action") == "BLOCKED" for x in grupo):
                    return True
        info = ev.get("sensitiveInformationPolicy") or {}
        for grupo in info.values():
            if isinstance(grupo, list) and any(x.get("action") == "BLOCKED" for x in grupo):
                return True
    return False
