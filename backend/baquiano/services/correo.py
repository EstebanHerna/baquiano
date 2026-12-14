"""Correos de aviso con SES. Nunca llevan datos sensibles."""

from __future__ import annotations

import boto3

from baquiano import config

_ses = None


def ses():
    global _ses
    if _ses is None:
        _ses = boto3.client("sesv2", region_name=config.REGION)
    return _ses


def aviso(destino: str, motivo: str) -> bool:
    if not config.REMITENTE or not destino:
        return False
    cuerpo = (
        "Hola,\n\nTienes una novedad en tu tramite en Baquiano: "
        f"{motivo}.\n\nEntra para ver el siguiente paso: {config.URL_APP}\n\n"
        "Este correo no contiene datos personales. Si no reconoces este mensaje, ignoralo."
    )
    ses().send_email(
        FromEmailAddress=config.REMITENTE,
        Destination={"ToAddresses": [destino]},
        Content={
            "Simple": {
                "Subject": {"Data": "Novedad en tu tramite", "Charset": "UTF-8"},
                "Body": {"Text": {"Data": cuerpo, "Charset": "UTF-8"}},
            }
        },
    )
    return True
