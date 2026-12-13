"""PDFs del kit de ventanilla y del derecho de peticion (fpdf2, fuente UTF-8)."""

from __future__ import annotations

import os
from datetime import date

from fpdf import FPDF

_FUENTE = os.path.join(os.path.dirname(__file__), "..", "assets", "DejaVuSans.ttf")


def _doc() -> FPDF:
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    if os.path.exists(_FUENTE):
        pdf.add_font("DejaVu", "", _FUENTE)
        pdf.set_font("DejaVu", size=12)
    else:
        pdf.set_font("Helvetica", size=12)
    return pdf


def _texto(pdf: FPDF, contenido: str, alto: float = 7) -> None:
    pdf.multi_cell(0, alto, contenido, new_x="LMARGIN", new_y="NEXT")


def kit_ventanilla(ficha: dict, requisitos: list[dict], fecha: date) -> bytes:
    pdf = _doc()
    pdf.set_font_size(16)
    _texto(pdf, f"Kit de ventanilla: {ficha.get('nombre', '')}", 9)
    pdf.set_font_size(12)
    _texto(pdf, f"Preparado con Baquiano el {fecha.isoformat()}. Fuente oficial: {ficha.get('urlSuit', '')}")
    pdf.ln(3)
    _texto(pdf, "Documentos que llevo:")
    for r in requisitos:
        marca = "[x]" if r.get("estado") == "VALIDO" else "[ ]"
        _texto(pdf, f"  {marca} {r.get('descripcion') or r.get('reqId')}")
    pdf.ln(3)
    canales = ficha.get("canales") or []
    if canales:
        _texto(pdf, "Donde hacerlo:")
        for c in canales:
            _texto(pdf, f"  - {c}")
    pdf.ln(3)
    pdf.set_font_size(11)
    _texto(pdf, "Hoja para el funcionario")
    _texto(pdf, f"Tramite: {ficha.get('nombre', '')}. Entidad: {ficha.get('entidad', '')}.")
    _texto(pdf, "La persona trae los documentos marcados arriba. Gracias por su atencion.")
    return bytes(pdf.output())


def derecho_peticion(texto_cuerpo: str, datos: dict, fecha: date) -> bytes:
    """El cuerpo lo redacta el modelo con marcadores; los datos personales se insertan aqui, fuera del modelo."""
    cuerpo = texto_cuerpo
    for marcador, valor in {
        "{NOMBRE}": datos.get("nombre", ""),
        "{CEDULA}": datos.get("cedula", ""),
        "{DIRECCION}": datos.get("direccion", ""),
        "{CORREO}": datos.get("correo", ""),
        "{TELEFONO}": datos.get("telefono", ""),
        "{ENTIDAD}": datos.get("entidad", ""),
        "{CIUDAD}": datos.get("ciudad", ""),
    }.items():
        cuerpo = cuerpo.replace(marcador, valor)
    pdf = _doc()
    _texto(pdf, f"{datos.get('ciudad', '')}, {fecha.isoformat()}")
    pdf.ln(4)
    _texto(pdf, cuerpo)
    return bytes(pdf.output())
