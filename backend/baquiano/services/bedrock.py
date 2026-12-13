"""Cliente de Bedrock Runtime.

El proyecto vive en us-east-2, pero Nova Lite y Nova Pro solo estan dentro de
us-east-1. Converse no crea recursos, asi que se invoca alla con el id del
modelo dentro de esa region (sin perfiles de inferencia entre regiones).
"""

from __future__ import annotations

import json
import re
from typing import Any

import boto3
from botocore.config import Config

from baquiano import config

_runtime = None


def runtime():
    global _runtime
    if _runtime is None:
        _runtime = boto3.client(
            "bedrock-runtime",
            region_name=config.BEDROCK_RUNTIME_REGION,
            config=Config(retries={"max_attempts": 4, "mode": "adaptive"}, read_timeout=25, connect_timeout=5),
        )
    return _runtime


def texto(prompt: str, sistema: str, modelo: str | None = None, max_tokens: int = 900, temperatura: float = 0.2) -> str:
    r = runtime().converse(
        modelId=modelo or config.MODELO_AGENTE,
        system=[{"text": sistema}],
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": temperatura},
    )
    return _extraer_texto(r)


def con_imagen(prompt: str, sistema: str, imagen: bytes, formato: str, max_tokens: int = 900) -> str:
    """formato: 'jpeg' | 'png' | 'webp' (imagen) o 'pdf' (documento)."""
    if formato == "pdf":
        bloque = {"document": {"format": "pdf", "name": "documento", "source": {"bytes": imagen}}}
    else:
        bloque = {"image": {"format": formato, "source": {"bytes": imagen}}}
    r = runtime().converse(
        modelId=config.MODELO_VISION,
        system=[{"text": sistema}],
        messages=[{"role": "user", "content": [bloque, {"text": prompt}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0.1},
    )
    return _extraer_texto(r)


def _extraer_texto(r: dict[str, Any]) -> str:
    partes = r["output"]["message"]["content"]
    return "".join(p.get("text", "") for p in partes).strip()


def json_de(texto_modelo: str) -> dict[str, Any]:
    """Extrae el primer objeto JSON de la respuesta del modelo."""
    limpio = re.sub(r"^```(?:json)?|```$", "", texto_modelo.strip(), flags=re.MULTILINE).strip()
    inicio = limpio.find("{")
    fin = limpio.rfind("}")
    if inicio == -1 or fin == -1:
        raise ValueError("La respuesta del modelo no trae JSON")
    return json.loads(limpio[inicio : fin + 1])
