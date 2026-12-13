"""Revisor de documentos (asincrono, lo invoca la API).

Modo `requisito`: verifica que la foto sea el documento pedido, legible y vigente.
Modo `guia`: explica una captura de pantalla de una pagina oficial.
Guarda solo el veredicto y borra la imagen apenas termina.
"""

from __future__ import annotations

import logging

from baquiano.repo import dynamo
from baquiano.services import bedrock, documentos

log = logging.getLogger()
log.setLevel(logging.INFO)

SISTEMA_REVISOR = (
    "Revisas documentos colombianos para saber si sirven para un tramite. "
    "No transcribas numeros de documento, nombres ni direcciones. "
    "Responde solo con JSON valido."
)

SISTEMA_GUIA = (
    "Explicas capturas de pantalla de paginas del gobierno colombiano a personas con poca experiencia digital. "
    "No repitas datos personales que aparezcan en la imagen."
)


def handler(evento, _contexto):
    user_id, exp_id, doc_id = evento["userId"], evento["expId"], evento["docId"]
    llave, modo, req_id = evento["llave"], evento["modo"], evento.get("reqId")
    repo = dynamo.Repo(user_id)
    try:
        imagen, formato = documentos.leer(llave, user_id)
        if modo == "guia":
            guia = bedrock.con_imagen(
                "Explica en maximo 7 pasos numerados que debe hacer la persona en esta pantalla. "
                "Usa referencias visuales (color, posicion, texto del boton). Marca los campos que piden datos personales.",
                SISTEMA_GUIA, imagen, formato, max_tokens=700,
            )
            repo.guardar_revision(exp_id, doc_id, {"estado": "LISTO", "modo": modo, "guia": guia})
            return {"ok": True}

        exp = repo.obtener_expediente(exp_id)
        ficha = dynamo.ficha_tramite(exp["tramiteId"]) or {}
        req = next(r for r in ficha.get("requisitos", []) if r["id"] == req_id)
        vigencia = req.get("vigenciaDias")
        prompt = (
            f"Requisito: {req['descripcion']}. Tipo de documento esperado: {req['tipoDocumento']}. "
            + (f"Debe tener maximo {vigencia} dias desde su expedicion. " if vigencia else "")
            + f"Criterio adicional: {req.get('comoVerificar', 'ninguno')}. "
            "Responde con este JSON: {\"esDocumentoCorrecto\": bool, \"legible\": bool, "
            "\"fechaExpedicion\": \"AAAA-MM-DD o null\", \"cumple\": bool, \"confianza\": \"alta|media|baja\", "
            "\"motivo\": \"una frase en espanol sencillo\"}"
        )
        veredicto = bedrock.json_de(bedrock.con_imagen(prompt, SISTEMA_REVISOR, imagen, formato, max_tokens=400))
        cumple = bool(veredicto.get("cumple")) and veredicto.get("confianza") != "baja"
        if veredicto.get("confianza") == "baja":
            motivo = "No pude verlo con claridad. Toma otra foto con buena luz, sin reflejos y de frente."
        else:
            motivo = str(veredicto.get("motivo", ""))[:300]
        repo.actualizar_requisito(exp_id, req_id, "VALIDO" if cumple else "RECHAZADO", motivo, req["descripcion"])
        repo.guardar_revision(exp_id, doc_id, {"estado": "LISTO", "modo": modo, "reqId": req_id, "cumple": cumple, "motivo": motivo})
        return {"ok": True}
    except Exception:
        log.exception("Fallo la revision")
        repo.guardar_revision(exp_id, doc_id, {"estado": "ERROR", "modo": modo, "motivo": "No pude revisar el archivo. Intenta de nuevo."})
        return {"ok": False}
    finally:
        try:
            documentos.borrar(llave)
        except Exception:
            log.warning("No se pudo borrar la imagen; la regla de ciclo de vida la elimina en 24 h")
