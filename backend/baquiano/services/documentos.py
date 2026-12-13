"""Fotos y PDFs en S3.

La foto va directo del navegador a S3 con un POST prefirmado limitado en tipo
y tamano. Nunca pasa por Lambda ni por API Gateway. Se borra apenas el revisor
emite su veredicto y, por regla de ciclo de vida, nunca dura mas de 1 dia.
"""

from __future__ import annotations

import uuid

import boto3
from botocore.config import Config

from baquiano import config

TIPOS = {"image/jpeg": "jpeg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}
MAX_BYTES = 5 * 1024 * 1024

_s3 = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3", region_name=config.REGION, config=Config(signature_version="s3v4"))
    return _s3


def llave_subida(user_id: str, exp_id: str) -> str:
    return f"uploads/{user_id}/{exp_id}/{uuid.uuid4().hex}"


def post_prefirmado(user_id: str, exp_id: str, content_type: str) -> dict:
    if content_type not in TIPOS:
        raise ValueError("Tipo de archivo no permitido")
    llave = llave_subida(user_id, exp_id)
    post = s3().generate_presigned_post(
        Bucket=config.BUCKET_DOCS,
        Key=llave,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},
            ["content-length-range", 1, MAX_BYTES],
        ],
        ExpiresIn=300,
    )
    return {"llave": llave, "post": post}


def leer(llave: str, user_id: str) -> tuple[bytes, str]:
    if not llave.startswith(f"uploads/{user_id}/"):
        raise PermissionError("La llave no pertenece al usuario")
    obj = s3().get_object(Bucket=config.BUCKET_DOCS, Key=llave)
    tipo = obj.get("ContentType", "")
    if tipo not in TIPOS:
        raise ValueError("Tipo de archivo no permitido")
    datos = obj["Body"].read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise ValueError("Archivo demasiado grande")
    return datos, TIPOS[tipo]


def borrar(llave: str) -> None:
    s3().delete_object(Bucket=config.BUCKET_DOCS, Key=llave)


def guardar_pdf(user_id: str, exp_id: str, nombre: str, datos: bytes) -> str:
    llave = f"pdf/{user_id}/{exp_id}/{nombre}-{uuid.uuid4().hex[:6]}.pdf"
    s3().put_object(Bucket=config.BUCKET_DOCS, Key=llave, Body=datos, ContentType="application/pdf")
    return llave


def url_descarga(llave: str, user_id: str) -> str:
    if f"/{user_id}/" not in llave:
        raise PermissionError("La llave no pertenece al usuario")
    return s3().generate_presigned_url(
        "get_object", Params={"Bucket": config.BUCKET_DOCS, "Key": llave}, ExpiresIn=300
    )


def borrar_prefijos_usuario(user_id: str) -> int:
    total = 0
    for prefijo in (f"uploads/{user_id}/", f"pdf/{user_id}/"):
        pag = s3().get_paginator("list_objects_v2")
        for pagina in pag.paginate(Bucket=config.BUCKET_DOCS, Prefix=prefijo):
            objs = [{"Key": o["Key"]} for o in pagina.get("Contents", [])]
            if objs:
                s3().delete_objects(Bucket=config.BUCKET_DOCS, Delete={"Objects": objs})
                total += len(objs)
    return total
