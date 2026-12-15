# Baquiano

Agente que acompaña a una persona hasta terminar un trámite del Estado colombiano: recuerda dónde quedó (expediente), revisa sus documentos, prepara lo que debe llevar a la ventanilla, redacta derechos de petición y le avisa antes de que venzan los plazos. Es un apoyo; no reemplaza la ventanilla ni radica en nombre de nadie.

Hackathon AWS desde Cero (Código Facilito), Reto 3: Impacto Social. Equipo Los Ki(e)roamigos.

Demo en línea: https://main.d22ajw6o20tirs.amplifyapp.com (el chat funciona sin cuenta; para expediente, documentos y recordatorios crea una cuenta con correo o entra con Google). Usa solo datos de prueba.

## Arquitectura

Todo vive en `us-east-2` (región del proyecto). Solo la llamada a Amazon Nova va al endpoint de Bedrock en `us-east-1`.

| Pieza | Servicio |
|---|---|
| Web | AWS Amplify Hosting (React + Vite) |
| Acceso | Amazon Cognito (Essentials): registro y acceso con correo y contraseña; Google es opcional |
| API | Amazon API Gateway REST + autorizador Cognito para rutas privadas + límites de tasa |
| Asistente | AWS Lambda (Python 3.12, arm64) + Strands Agents + Amazon Bedrock Nova Lite |
| Revisión de fotos y documentos | AWS Lambda + Amazon Bedrock Nova (Lite en el demo; Pro configurable) |
| Protección de datos | Amazon Bedrock Guardrails (ApplyGuardrail en entrada y salida) |
| Expedientes y métricas | Amazon DynamoDB (tabla única, TTL) |
| Documentos y audio | Amazon S3 (fotos se borran al revisarlas; reglas de 24 h y 30 días) |
| Voz | Amazon Polly (Lupe / Mia) |
| Recordatorios | Amazon EventBridge Scheduler; el envío de correos usa Amazon SES cuando se configura un remitente |
| Operación | Amazon CloudWatch, AWS X-Ray, AWS Budgets, AWS Secrets Manager |
| Infraestructura | AWS CDK (Python) |

El asistente de conversación usa Nova Lite. La revisión de imágenes y documentos usa el modelo de `modeloVision`: en el demo es Nova Lite porque Nova Pro quedó pendiente de la verificación de la cuenta; se cambia con `-ModeloVision amazon.nova-pro-v1:0` sin tocar código. El inicio de sesión normal se hace con contraseña; Cognito envía un código para confirmar el correo al registrarse. El código de acceso por correo y los correos de recordatorio requieren configurar SES y su remitente; el modo Google también requiere configuración propia.

Diagrama y descripción de la arquitectura construida: [docs/propuesta-tecnica.md](./docs/propuesta-tecnica.md).

## Estructura

```
backend/      código de las Lambdas (paquete baquiano) y pruebas
catalog/      fichas de trámites (fuente: SUIT); las marcadas PENDIENTE no se cargan
infra/        CDK: BaquianoDatos, BaquianoBackend, BaquianoObservabilidad
scripts/      construir_capa.py, cargar_catalogo.py
frontend/     aplicación web React + Vite
docs/         propuesta técnica y diagrama de arquitectura
video/        guion del video e intro animada (intro.py)
```

## Despliegue

Requisitos: Python 3.12+, Node 20+, AWS CLI 2.32+, `npm i -g aws-cdk`, sesión con `aws login --profile baquiano --region us-east-2`.

```
python -m pip install -r backend/requirements-dev.txt -r infra/requirements.txt
python -m pytest backend
cd frontend
npm ci
npm run build
cd ..
python scripts/construir_capa.py
cd infra
cdk bootstrap aws://ID_DE_TU_CUENTA/us-east-2 --profile baquiano
cdk deploy --all --profile baquiano -c remitente=CORREO_VERIFICADO_EN_SES -c origenes=https://URL_DE_AMPLIFY
cd ..
python scripts/cargar_catalogo.py --profile baquiano
```

Configurar `remitente` es necesario para habilitar los correos de recordatorio y el factor opcional de acceso con código de un solo uso. Sin remitente, Cognito conserva el acceso por contraseña y la confirmación de registro con su envío de correo predeterminado; los recordatorios no envían correo. Para recibir correo en producción, la identidad de SES debe estar verificada y la cuenta debe tener autorización de envío fuera del sandbox en `us-east-2`.

## Datos

Solo datos públicos (fichas del SUIT y normas) y datos de prueba. Los datos personales de la petición se insertan en el PDF fuera del modelo y no se guardan. La cuenta se puede borrar por completo con `DELETE /me`.

Para excluir cuentas de QA de las métricas públicas, despliega con `-c usuariosPrueba=SUB_COGNITO_1,SUB_COGNITO_2` (usa los identificadores `sub` de Cognito, no correos). La exclusión aplica a métricas futuras; las métricas agregadas anteriores no identifican cuentas y no se modifican retroactivamente.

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
