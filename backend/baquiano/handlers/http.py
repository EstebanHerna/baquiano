"""Utilidades para respuestas de API Gateway (integracion proxy)."""

from __future__ import annotations

import json
import os
from typing import Any

ORIGENES = [o.strip() for o in os.environ.get("ORIGEN_PERMITIDO", "*").split(",") if o.strip()]
_origen_actual = ORIGENES[0] if ORIGENES else "*"


def fijar_origen(evento: dict[str, Any]) -> None:
    """Responde CORS solo a los origenes configurados (web en Amplify y desarrollo local)."""
    global _origen_actual
    headers = {k.lower(): v for k, v in (evento.get("headers") or {}).items()}
    origen = headers.get("origin", "")
    _origen_actual = origen if origen in ORIGENES else ORIGENES[0]


def respuesta(status: int, cuerpo: Any) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            "Access-Control-Allow-Origin": _origen_actual,
            "Vary": "Origin",
            "Access-Control-Allow-Headers": "Authorization,Content-Type",
            "Cache-Control": "no-store",
        },
        "body": json.dumps(cuerpo, ensure_ascii=False, default=str),
    }


def usuario(evento: dict[str, Any]) -> str | None:
    """El id sale del token validado por el autorizador de Cognito, nunca del cuerpo."""
    claims = (evento.get("requestContext") or {}).get("authorizer", {}).get("claims") or {}
    return claims.get("sub")


def correo(evento: dict[str, Any]) -> str | None:
    claims = (evento.get("requestContext") or {}).get("authorizer", {}).get("claims") or {}
    return claims.get("email")


def cuerpo(evento: dict[str, Any]) -> dict[str, Any]:
    raw = evento.get("body") or "{}"
    if len(raw) > 20_000:
        raise ValueError("Cuerpo demasiado grande")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Cuerpo invalido")
    return data


def ruta(evento: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
    fijar_origen(evento)
    return evento.get("httpMethod", ""), evento.get("resource", ""), evento.get("pathParameters") or {}
