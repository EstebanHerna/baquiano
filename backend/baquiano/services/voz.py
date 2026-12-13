"""Voz de salida con Amazon Polly, con cache en S3 por huella del texto."""

from __future__ import annotations

import hashlib

import boto3
from botocore.exceptions import ClientError

from baquiano import config
from baquiano.services.documentos import s3

VOCES = {"es-US": "Lupe", "es-MX": "Mia"}

_polly = None


def polly():
    global _polly
    if _polly is None:
        _polly = boto3.client("polly", region_name=config.REGION)
    return _polly


def audio_url(texto: str, idioma: str = "es-US") -> str:
    texto = texto.strip()[:2900]
    if not texto:
        raise ValueError("Texto vacio")
    voz = VOCES.get(idioma, "Lupe")
    huella = hashlib.sha256(f"{voz}|{texto}".encode()).hexdigest()
    llave = f"tts/{huella}.mp3"
    try:
        s3().head_object(Bucket=config.BUCKET_AUDIO, Key=llave)
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("404", "NoSuchKey", "NotFound"):
            raise
        r = polly().synthesize_speech(Text=texto, VoiceId=voz, Engine="neural", OutputFormat="mp3", LanguageCode=idioma)
        s3().put_object(Bucket=config.BUCKET_AUDIO, Key=llave, Body=r["AudioStream"].read(), ContentType="audio/mpeg")
    return s3().generate_presigned_url(
        "get_object", Params={"Bucket": config.BUCKET_AUDIO, "Key": llave}, ExpiresIn=3600
    )
