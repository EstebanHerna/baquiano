"""Pruebas de persistencia con DynamoDB simulado (moto): estados, metricas, aislamiento y propuestas."""

import os

import boto3
import pytest
from moto import mock_aws

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-2")
os.environ["AWS_REGION"] = "us-east-2"
os.environ["TABLA"] = "baquiano-test"
os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

from baquiano.domain.estados import Estado, TransicionInvalida  # noqa: E402
from baquiano.repo import dynamo  # noqa: E402


@pytest.fixture
def tabla():
    with mock_aws():
        dynamo._dynamo = None
        boto3.client("dynamodb", region_name="us-east-2").create_table(
            TableName="baquiano-test",
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[
                {"AttributeName": n, "AttributeType": "S"} for n in ("pk", "sk", "gsi1pk", "gsi1sk")
            ],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            GlobalSecondaryIndexes=[{
                "IndexName": "gsi1",
                "KeySchema": [{"AttributeName": "gsi1pk", "KeyType": "HASH"}, {"AttributeName": "gsi1sk", "KeyType": "RANGE"}],
                "Projection": {"ProjectionType": "ALL"},
            }],
        )
        yield
        dynamo._dynamo = None


def _metricas(tramite):
    m = {i["sk"].split("#")[0]: i for i in dynamo.metricas()}
    return m.get(tramite, {})


def test_crear_y_retomar(tabla):
    repo = dynamo.Repo("ana")
    exp = repo.crear_expediente("eps", "Afiliacion EPS")
    repo.actualizar_requisito(exp["expId"], "cedula", "PENDIENTE", descripcion="Cedula")
    repo.actualizar_campos(exp["expId"], {"resumen": "Falta el certificado"})
    leido = repo.obtener_expediente(exp["expId"])
    assert leido["estado"] == "DIAGNOSTICO"
    assert leido["resumen"] == "Falta el certificado"
    assert leido["requisitos"][0]["reqId"] == "cedula"
    assert _metricas("eps")["iniciados"] == 1


def test_aislamiento_entre_usuarios(tabla):
    exp = dynamo.Repo("ana").crear_expediente("eps", "Afiliacion EPS")
    with pytest.raises(dynamo.NoEncontrado):
        dynamo.Repo("beto").obtener_expediente(exp["expId"])
    assert dynamo.Repo("beto").listar_expedientes() == []


def test_transicion_invalida_no_cambia_nada(tabla):
    repo = dynamo.Repo("ana")
    exp = repo.crear_expediente("eps", "Afiliacion EPS")
    with pytest.raises(TransicionInvalida):
        repo.cambiar_estado(exp["expId"], "eps", Estado.RADICADO)
    assert repo.obtener_expediente(exp["expId"])["estado"] == "DIAGNOSTICO"
    assert "radicados" not in _metricas("eps")


def test_flujo_completo_suma_metricas(tabla):
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    for estado in (Estado.PREPARANDO, Estado.LISTO, Estado.RADICADO, Estado.RESPONDIDO, Estado.CERRADO):
        repo.cambiar_estado(exp_id, "eps", estado)
    m = _metricas("eps")
    assert (m["iniciados"], m["radicados"], m["completados"]) == (1, 1, 1)
    cerrado = repo.obtener_expediente(exp_id)
    assert "gsi1pk" not in cerrado and "expiraEn" in cerrado


def test_cuenta_de_prueba_no_suma_metricas(tabla, monkeypatch):
    monkeypatch.setattr(dynamo.config, "USUARIOS_PRUEBA", frozenset({"ana"}))
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    for estado in (Estado.PREPARANDO, Estado.LISTO, Estado.RADICADO, Estado.RESPONDIDO, Estado.CERRADO):
        repo.cambiar_estado(exp_id, "eps", estado)

    assert dynamo.metricas() == []


def test_propuesta_se_usa_una_sola_vez(tabla):
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    prop = repo.crear_propuesta(exp_id, "cierre", {"resultado": "ok"}, "Cerrar")
    assert repo.tomar_propuesta(prop)["accion"] == "cierre"
    with pytest.raises(dynamo.NoEncontrado):
        repo.tomar_propuesta(prop)
    with pytest.raises(dynamo.NoEncontrado):
        dynamo.Repo("beto").tomar_propuesta(prop)


def test_cuota_diaria(tabla):
    repo = dynamo.Repo("ana")
    for _ in range(3):
        repo.consumir_cuota(3)
    with pytest.raises(dynamo.ErrorCuota):
        repo.consumir_cuota(3)


def test_borrar_todo(tabla):
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    repo.actualizar_requisito(exp_id, "cedula", "PENDIENTE")
    assert repo.borrar_todo() >= 3
    assert repo.listar_expedientes() == []
    assert _metricas("eps")["iniciados"] == 1  # las metricas agregadas no son datos personales


def test_inactivos(tabla):
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    assert [i["expId"] for i in dynamo.expedientes_inactivos("9999")] == [exp_id]
    repo.cambiar_estado(exp_id, "eps", Estado.INACTIVO)
    assert dynamo.expedientes_inactivos("9999") == []


def _evento(metodo, recurso, params, cuerpo):
    import json as _json
    return {"httpMethod": metodo, "resource": recurso, "pathParameters": params, "body": _json.dumps(cuerpo),
            "headers": {}, "requestContext": {"authorizer": {"claims": {"sub": "ana", "email": "ana@example.com"}}}}


def test_captura_libre_solo_en_modo_guia(tabla):
    from baquiano.handlers import api
    r = api.handler(_evento("POST", "/expedientes/{expId}/revisiones", {"expId": "libre"},
                            {"llave": "uploads/ana/libre/x", "modo": "requisito", "reqId": "a"}), None)
    assert r["statusCode"] == 400


def test_captura_ajena_rechazada(tabla):
    from baquiano.handlers import api
    r = api.handler(_evento("POST", "/expedientes/{expId}/revisiones", {"expId": "libre"},
                            {"llave": "uploads/beto/libre/x", "modo": "guia"}), None)
    assert r["statusCode"] == 403


@pytest.mark.parametrize(("remitente", "esperado"), [("", False), ("avisos@example.com", True)])
def test_confirmacion_indica_si_hay_correo_configurado(tabla, monkeypatch, remitente, esperado):
    from baquiano import config
    from baquiano.handlers import api

    monkeypatch.setattr(config, "REMITENTE", remitente)
    monkeypatch.setattr(api.recordatorios, "programar", lambda *_: "rec-prueba")
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    prop_id = repo.crear_propuesta(
        exp_id,
        "recordatorio",
        {"fechaHora": "2099-01-01T08:00:00", "motivo": "Aviso de prueba"},
        "Aviso de prueba",
    )

    r = api.handler(_evento(
        "POST",
        "/expedientes/{expId}/confirmaciones",
        {"expId": exp_id},
        {"propId": prop_id},
    ), None)

    import json as _json
    assert r["statusCode"] == 200
    assert _json.loads(r["body"])["correoConfigurado"] is esperado


def test_recordatorio_vencido_no_consume_propuesta(tabla, monkeypatch):
    from baquiano.handlers import api

    monkeypatch.setattr(api.recordatorios, "programar", lambda *_: pytest.fail("No debe programar un aviso vencido"))
    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    prop_id = repo.crear_propuesta(
        exp_id,
        "recordatorio",
        {"fechaHora": "2000-01-01T08:00:00", "motivo": "Aviso vencido"},
        "Aviso vencido",
    )

    r = api.handler(_evento(
        "POST",
        "/expedientes/{expId}/confirmaciones",
        {"expId": exp_id},
        {"propId": prop_id},
    ), None)

    assert r["statusCode"] == 400
    assert repo.obtener_propuesta(prop_id)["estado"] == "PENDIENTE"


@pytest.mark.parametrize("enviado", [False, True])
def test_recordatorio_no_registra_correo_no_enviado(tabla, monkeypatch, enviado):
    from baquiano.handlers import programados

    repo = dynamo.Repo("ana")
    exp_id = repo.crear_expediente("eps", "Afiliacion EPS")["expId"]
    monkeypatch.setattr(programados.correo, "aviso", lambda *_: enviado)

    resultado = programados.recordatorio({"userId": "ana", "expId": exp_id}, None)
    eventos = repo.obtener_expediente(exp_id)["eventos"]

    assert resultado["correoEnviado"] is enviado
    assert ("aviso_enviado" in [evento["evento"] for evento in eventos]) is enviado


def test_metricas_publicas_sin_datos_personales(tabla):
    from baquiano.handlers import api
    dynamo.Repo("ana").crear_expediente("eps", "Afiliacion EPS")
    r = api.handler({"httpMethod": "GET", "resource": "/impacto", "headers": {}}, None)
    import json as _json
    cuerpo = _json.loads(r["body"])
    assert r["statusCode"] == 200
    assert "ana" not in r["body"]
    assert cuerpo["metricas"][0]["iniciados"] == 1
