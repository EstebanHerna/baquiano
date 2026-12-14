import os

import aws_cdk as cdk

from stacks.backend import BackendStack
from stacks.datos import DatosStack
from stacks.observabilidad import ObservabilidadStack

app = cdk.App()
ctx = app.node.try_get_context
# La cuenta sale de la sesion activa (aws login); no se guarda en el repositorio.
env = cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region="us-east-2")
origenes = (ctx("origenes") or "http://localhost:5173").split(",")
remitente = ctx("remitente") or ""
url_app = ctx("urlApp") or origenes[0]
usuarios_prueba = [u.strip() for u in (ctx("usuariosPrueba") or "").split(",") if u.strip()]

datos = DatosStack(app, "BaquianoDatos", env=env, origenes=origenes)
backend = BackendStack(app, "BaquianoBackend", env=env, datos=datos, origenes=origenes,
                       remitente=remitente, url_app=url_app,
                       usuarios_prueba=usuarios_prueba,
                       modelo_vision=ctx("modeloVision") or "amazon.nova-pro-v1:0",
                       google_client_id=ctx("googleClientId") or "",
                       dominio_cognito=ctx("dominioCognito") or "")
ObservabilidadStack(app, "BaquianoObservabilidad", env=env, backend=backend,
                    correo_alertas=ctx("correoAlertas") or remitente)

cdk.Tags.of(app).add("proyecto", "baquiano")
app.synth()
