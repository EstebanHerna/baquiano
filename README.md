# Baquiano

Agente que acompaña a una persona hasta terminar un trámite del Estado colombiano: recuerda dónde quedó (expediente), revisa sus documentos, prepara lo que debe llevar a la ventanilla, redacta derechos de petición y le avisa antes de que venzan los plazos. Es un apoyo; no reemplaza la ventanilla ni radica en nombre de nadie.

Hackathon AWS desde Cero (Código Facilito), Reto 3: Impacto Social. Equipo Los Ki(e)roamigos.

## Arquitectura

Todo vive en `us-east-2` (región del proyecto). Solo la llamada a Amazon Nova va al endpoint de Bedrock en `us-east-1`.

| Pieza | Servicio |
|---|---|
| Web | AWS Amplify Hosting (React + Vite) |
| Acceso | Amazon Cognito (Essentials): correo y contraseña, o Google por federación |
| API | Amazon API Gateway REST + autorizador Cognito + límites de tasa |
| Agente | AWS Lambda (Python 3.12, arm64) + Strands Agents + Amazon Bedrock (Nova Lite / Nova Pro) |
| Protección de datos | Amazon Bedrock Guardrails (ApplyGuardrail en entrada y salida) |
| Expedientes y métricas | Amazon DynamoDB (tabla única, TTL) |
| Documentos y audio | Amazon S3 (fotos se borran al revisarlas; reglas de 24 h y 30 días) |
| Voz | Amazon Polly (Lupe / Mia) |
| Recordatorios | Amazon EventBridge Scheduler + Amazon SES |
| Operación | Amazon CloudWatch, AWS X-Ray, AWS Budgets, AWS Secrets Manager |
| Infraestructura | AWS CDK (Python) |

## Estructura

```
backend/      código de las Lambdas (paquete baquiano) y pruebas
catalog/      fichas de trámites (fuente: SUIT); las marcadas PENDIENTE no se cargan
infra/        CDK: BaquianoDatos, BaquianoBackend, BaquianoObservabilidad
scripts/      construir_capa.py, cargar_catalogo.py
frontend/     web (en construcción)
```

## Despliegue

Requisitos: Python 3.12+, Node 20+, AWS CLI 2.32+, `npm i -g aws-cdk`, sesión con `aws login --profile baquiano --region us-east-2`.

```
python -m pip install -r backend/requirements-dev.txt -r infra/requirements.txt
python -m pytest backend
python scripts/construir_capa.py
cd infra
cdk bootstrap aws://ID_DE_TU_CUENTA/us-east-2 --profile baquiano
cdk deploy --all --profile baquiano -c remitente=CORREO_VERIFICADO_EN_SES -c origenes=https://URL_DE_AMPLIFY
cd ..
python scripts/cargar_catalogo.py --profile baquiano
```

El correo remitente debe estar verificado en Amazon SES (us-east-2) antes del despliegue; Cognito lo usa para enviar los códigos de acceso.

## Datos

Solo datos públicos (fichas del SUIT y normas) y datos de prueba. Los datos personales de la petición se insertan en el PDF fuera del modelo y no se guardan. La cuenta se puede borrar por completo con `DELETE /me`.

## Web

Publicada en AWS Amplify Hosting con `publicar-web.ps1`. Pantallas: inicio, conversación (dictado por voz, lectura en voz con Polly, capturas de pantalla para la guía de página), mis trámites, expediente, impacto (cifras públicas y anónimas) y ajustes (tamaño de letra, lectura fácil, borrar datos).

## Inicio de sesión con Google (opcional)

1. En Google Cloud Console crea un cliente OAuth de tipo "Aplicación web".
   - Orígenes autorizados de JavaScript: `https://baquiano-tramites.auth.us-east-2.amazoncognito.com`
   - URI de redireccionamiento autorizado: `https://baquiano-tramites.auth.us-east-2.amazoncognito.com/oauth2/idpresponse`
2. Guarda el client secret en AWS Secrets Manager (nunca en el repositorio):
   `aws secretsmanager create-secret --name baquiano/google-client-secret --secret-string "EL_SECRETO" --profile baquiano --region us-east-2`
3. Despliega con el client id: `.\deploy.ps1 -GoogleClientId "XXXX.apps.googleusercontent.com"` y vuelve a publicar la web con `.\publicar-web.ps1`.

Se usa la federación de Cognito en lugar de un servidor propio como Keycloak: no hay servidor que mantener y los tokens son los mismos que valida API Gateway.
