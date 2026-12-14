from datetime import date

import pytest

from baquiano.agent.herramientas import buscar_en_catalogo
from baquiano.domain.dominios import es_oficial
from baquiano.domain.estados import Estado, TransicionInvalida, origenes_validos, validar_transicion
from baquiano.domain.plazos import es_habil, plazo_peticion, restar_dias_habiles, sumar_dias_habiles


class TestPlazos:
    def test_cruza_festivos_de_diciembre(self):
        # 8 y 25 de diciembre de 2026 son festivos; el dia de radicado no cuenta.
        assert plazo_peticion(date(2026, 12, 4), "general") == date(2026, 12, 29)

    def test_festivo_trasladado_a_lunes(self):
        # Reyes Magos 2026 (martes 6 de enero) se traslada al lunes 12.
        assert not es_habil(date(2026, 1, 12))
        assert es_habil(date(2026, 1, 6))

    def test_fin_de_semana_no_es_habil(self):
        assert not es_habil(date(2026, 12, 12))  # sabado

    def test_documentos_10_dias(self):
        assert sumar_dias_habiles(date(2026, 3, 2), 10) == date(2026, 3, 16)

    def test_restar_es_inverso(self):
        limite = plazo_peticion(date(2026, 12, 4))
        assert restar_dias_habiles(limite, 15) == date(2026, 12, 4)

    def test_tipo_invalido(self):
        with pytest.raises(ValueError):
            plazo_peticion(date(2026, 1, 2), "urgente")


class TestEstados:
    def test_flujo_feliz(self):
        flujo = [Estado.DIAGNOSTICO, Estado.PREPARANDO, Estado.LISTO, Estado.RADICADO, Estado.RESPONDIDO, Estado.CERRADO]
        for a, b in zip(flujo, flujo[1:]):
            assert validar_transicion(a, b) == b

    def test_no_se_salta_pasos(self):
        with pytest.raises(TransicionInvalida):
            validar_transicion(Estado.DIAGNOSTICO, Estado.RADICADO)

    def test_cerrado_es_final(self):
        with pytest.raises(TransicionInvalida):
            validar_transicion(Estado.CERRADO, Estado.PREPARANDO)

    def test_desvio_plazo_vuelve_a_radicado(self):
        assert validar_transicion(Estado.PLAZO_VENCIDO, Estado.RADICADO) == Estado.RADICADO

    def test_origenes(self):
        assert origenes_validos(Estado.RADICADO) == ["LISTO", "PLAZO_VENCIDO"]


class TestDominios:
    @pytest.mark.parametrize("url", [
        "https://www.sisben.gov.co/Paginas/consulta.aspx",
        "https://bogota.gov.co/servicios",
        "https://gov.co/",
    ])
    def test_oficiales(self, url):
        assert es_oficial(url)

    @pytest.mark.parametrize("url", [
        "http://www.sisben.gov.co/",            # sin https
        "https://sisben.gov.co.estafa.com/",    # sufijo falso
        "https://gov.co.tramites-rapidos.net/",
        "https://evilgov.co/",
        "nota",
    ])
    def test_no_oficiales(self, url):
        assert not es_oficial(url)


def test_busqueda_catalogo():
    fichas = [
        {"id": "eps", "nombre": "Afiliacion al regimen subsidiado de salud", "palabrasClave": ["eps", "me sacaron de la eps"]},
        {"id": "cedula", "nombre": "Duplicado de la cedula", "palabrasClave": ["cedula", "perdi la cedula"]},
    ]
    assert buscar_en_catalogo("Me sacaron de la EPS y necesito cita", fichas)[0]["id"] == "eps"
    assert buscar_en_catalogo("perdí la cédula", fichas)[0]["id"] == "cedula"
    assert buscar_en_catalogo("licencia de conduccion", fichas) == []


def test_limpia_pensamiento_de_nova():
    from baquiano.agent.agente import limpiar_respuesta
    crudo = "<thinking>El usuario necesita algo.</thinking>\n¿A qué entidad va dirigida?"
    assert limpiar_respuesta(crudo) == "¿A qué entidad va dirigida?"


def test_cors_responde_al_origen_permitido(monkeypatch):
    import importlib
    monkeypatch.setenv("ORIGEN_PERMITIDO", "https://app.example.com,http://localhost:5173")
    from baquiano.handlers import http
    importlib.reload(http)
    http.ruta({"headers": {"Origin": "http://localhost:5173"}})
    assert http.respuesta(200, {})["headers"]["Access-Control-Allow-Origin"] == "http://localhost:5173"
    http.ruta({"headers": {"origin": "https://malo.example"}})
    assert http.respuesta(200, {})["headers"]["Access-Control-Allow-Origin"] == "https://app.example.com"


def test_guardrail_no_anonimiza_la_salida(monkeypatch):
    from baquiano.services import guardrail
    monkeypatch.setattr(guardrail.config, "GUARDRAIL_ID", "g")

    class Falso:
        def apply_guardrail(self, **_):
            return {"action": "GUARDRAIL_INTERVENED", "outputs": [{"text": "Llama a la Linea {PHONE}"}],
                    "assessments": [{"sensitiveInformationPolicy": {"piiEntities": [{"action": "ANONYMIZED"}]}}]}

    monkeypatch.setattr(guardrail, "_bedrock", lambda: Falso())
    assert guardrail.aplicar("Llama a la Linea 195", "OUTPUT").texto == "Llama a la Linea 195"
    r = guardrail.aplicar("Mi celular es 3001234567", "INPUT")
    assert r.anonimizado and "{PHONE}" in r.texto


def test_guardrail_registra_politica_sin_registrar_contenido(monkeypatch, caplog):
    import logging
    from baquiano.services import guardrail

    monkeypatch.setattr(guardrail.config, "GUARDRAIL_ID", "g")

    class Falso:
        def apply_guardrail(self, **_):
            return {
                "action": "GUARDRAIL_INTERVENED",
                "outputs": [],
                "assessments": [{"contentPolicy": {"filters": [{"type": "PROMPT_ATTACK", "action": "BLOCKED"}]}}],
            }

    monkeypatch.setattr(guardrail, "_bedrock", lambda: Falso())
    texto = "contenido privado de la persona"
    with caplog.at_level(logging.WARNING, logger=guardrail.__name__):
        resultado = guardrail.aplicar(texto, "INPUT")

    assert resultado.bloqueado
    assert "contentPolicy.filters" in caplog.text
    assert texto not in caplog.text


def test_herramientas_segun_modo():
    from baquiano.agent.herramientas import Contexto, construir
    nombres = lambda h: {getattr(t, "tool_name", getattr(t, "__name__", "")) for t in h}
    invitado = nombres(construir(Contexto(user_id=None, exp_id=None)))
    assert "guiar_pagina" not in invitado and "abrir_expediente" not in invitado and "buscar_tramite" in invitado
    con_cuenta = nombres(construir(Contexto(user_id="u", exp_id=None), con_enlace=True))
    assert {"guiar_pagina", "abrir_expediente", "proponer_kit"} <= con_cuenta
