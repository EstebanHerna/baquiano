# Propuesta técnica: arquitectura construida

Baquiano acompaña a las personas en trámites del Estado colombiano. Mantiene expedientes, revisa documentos, prepara PDFs y permite programar recordatorios. No radica trámites ni sustituye la atención de las entidades.

## Diagrama

```mermaid
flowchart LR
    P[Persona] --> W[Web React + Vite<br/>AWS Amplify]
    W -->|Registro, confirmación y contraseña| C[Amazon Cognito]
    W -->|Rutas privadas con token| G[Amazon API Gateway]
    W -->|Impacto y catálogo públicos| G

    G -->|Chat| L[Lambda de conversación<br/>Strands Agents]
    L --> R[Amazon Bedrock Guardrails]
    L -->|Nova Lite| B[Amazon Bedrock]

    G -->|Expedientes, documentos y confirmaciones| A[Lambda de API]
    A --> D[(Amazon DynamoDB)]
    A -->|URL prefirmada para carga| W
    W -->|Subida directa| S[(Amazon S3<br/>fotos, PDFs y audio)]
    A -->|Invoca revisión| V[Lambda revisora]
    V -->|Nova Pro: foto/documento| B
    V --> S
    A -->|Guarda PDF y genera enlace| S
    A -->|Enlace de descarga| W
    A -->|Voz| POL[Amazon Polly]

    A -->|Programa aviso confirmado| E[Amazon EventBridge Scheduler]
    E --> T[Lambda de recordatorio]
    T --> D
    T -->|Si hay remitente configurado| SES[Amazon SES]

    O[Amazon CloudWatch y X-Ray] -. telemetría .-> L
    O -. telemetría .-> A
    O -. telemetría .-> V
```

## Componentes implementados

- **Interfaz:** aplicación React y Vite publicada con AWS Amplify. Incluye conversación, acceso, expedientes, confirmación de acciones y ajustes de accesibilidad.
- **Identidad:** Amazon Cognito con registro por correo y contraseña, verificación del correo y rutas privadas protegidas por un autorizador de Cognito en API Gateway. Google es una integración opcional, no necesaria para el acceso con contraseña.
- **Asistente:** Lambda con Strands Agents y Amazon Nova Lite para la conversación. Guardrails revisa entradas y salidas.
- **Revisión visual:** una Lambda separada analiza fotos y documentos con Nova Pro. Las cargas se guardan en S3 y la revisión permite eliminar la foto al terminar; S3 también aplica expiración.
- **Trámites y documentos:** la API administra expedientes en DynamoDB, genera PDFs de forma determinista y entrega enlaces de descarga temporales desde S3.
- **Avisos:** una confirmación crea un evento de una sola ejecución en EventBridge Scheduler. La Lambda de recordatorio usa SES únicamente si se configura un remitente; el evento no contiene datos personales del trámite.
- **Métricas:** las cuentas de QA se pueden excluir de incrementos futuros mediante el contexto CDK `usuariosPrueba` con sus identificadores `sub` de Cognito. Los agregados existentes no guardan una relación con la cuenta y no se corrigen retroactivamente.
- **Voz y operación:** Polly sintetiza audio; CloudWatch y X-Ray reciben métricas, registros y trazas. Los recursos se definen en AWS CDK.

La infraestructura principal se despliega en `us-east-2`; las llamadas a Bedrock se hacen en `us-east-1`. Las fotos y documentos aceptados, controles de acceso, reglas de retención y límites se detallan en el código de `backend/` e `infra/`.

## Correo y estado de acceso

El flujo normal de inicio de sesión es correo y contraseña. Cognito confirma el correo al crear la cuenta. Configurar SES en el despliegue permite usar el remitente del proyecto para habilitar el factor de acceso opcional por código de correo y los correos de recordatorio. El envío en producción depende de que SES autorice a la cuenta a salir del sandbox y de que la identidad remitente esté verificada en `us-east-2`.

## Validación

Las pruebas unitarias del backend se ejecutan con `python -m pytest backend`; la compilación y verificación de tipos del frontend, con `npm ci` y `npm run build` desde `frontend/`. Una prueba completa contra AWS requiere una cuenta de prueba, una dirección de correo accesible y un despliegue configurado; no se considera validada por ejecutar solo las pruebas locales.
