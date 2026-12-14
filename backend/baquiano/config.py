"""Configuracion por variables de entorno (las define el CDK)."""

import os

REGION = os.environ.get("AWS_REGION", "us-east-2")
# En us-east-2 Nova solo existe por inferencia entre regiones, que el plan Free
# no permite. Los proyectos si pueden usar en otras regiones las APIs de
# Bedrock que no crean recursos, asi que el modelo se invoca en us-east-1.
BEDROCK_RUNTIME_REGION = os.environ.get("BEDROCK_RUNTIME_REGION", "us-east-1")
MODELO_AGENTE = os.environ.get("MODELO_AGENTE", "amazon.nova-lite-v1:0")
MODELO_VISION = os.environ.get("MODELO_VISION", "amazon.nova-pro-v1:0")

GUARDRAIL_ID = os.environ.get("GUARDRAIL_ID", "")
GUARDRAIL_VERSION = os.environ.get("GUARDRAIL_VERSION", "DRAFT")

TABLA = os.environ.get("TABLA", "baquiano")
BUCKET_DOCS = os.environ.get("BUCKET_DOCS", "")
BUCKET_AUDIO = os.environ.get("BUCKET_AUDIO", "")

SCHEDULER_GRUPO = os.environ.get("SCHEDULER_GRUPO", "baquiano")
SCHEDULER_ROL_ARN = os.environ.get("SCHEDULER_ROL_ARN", "")
RECORDATORIO_FN_ARN = os.environ.get("RECORDATORIO_FN_ARN", "")
REVISOR_FN_NAME = os.environ.get("REVISOR_FN_NAME", "")

REMITENTE = os.environ.get("REMITENTE", "")
URL_APP = os.environ.get("URL_APP", "")
USUARIOS_PRUEBA = frozenset(
    usuario.strip() for usuario in os.environ.get("USUARIOS_PRUEBA", "").split(",") if usuario.strip()
)

MAX_HERRAMIENTAS_POR_TURNO = int(os.environ.get("MAX_HERRAMIENTAS_POR_TURNO", "4"))
CUOTA_DIARIA = int(os.environ.get("CUOTA_DIARIA", "60"))
CUOTA_DIARIA_INVITADO = int(os.environ.get("CUOTA_DIARIA_INVITADO", "15"))

DIAS_RETENCION_CERRADO = 30
DIAS_INACTIVIDAD = 30
