# Guion de Baquiano

**Duración objetivo: 4:50 (máximo 5:00).** Reemplazar los textos entre corchetes durante la edición. La demostración debe usar una cuenta desechable y datos inventados; no grabar claves, códigos, información personal real ni la consola de AWS.

## 00:00–00:10 · Intro

**Imagen:** insertar al inicio la intro animada de 10 segundos del equipo.

**Voz:** (sin voz; dejar respirar la animación).

## 00:10–00:40 · El problema

**Imagen:** persona tratando de entender una lista de requisitos; luego, título “Un trámite, muchos pasos”.

**Voz:** “Hacer un trámite puede significar entender requisitos, reunir papeles, encontrar el canal correcto y no dejar vencer los plazos. El DANE encontró que, en 2024, el 18 por ciento de las personas de cinco años o más que usaron Internet utilizó herramientas de inteligencia artificial; en centros poblados y zonas rurales dispersas, fue el 8,1 por ciento. La tecnología no debería ser una barrera más. [DANE, ENTIC Hogares 2024](https://www.dane.gov.co/index.php/estadisticas-por-tema/tecnologia-e-innovacion/tecnologias-de-la-informacion-y-las-comunicaciones-tic/encuesta-de-tecnologias-de-la-informacion-y-las-comunicaciones-en-hogares-entic-hogares).”

## 00:40–03:10 · Demo de un trámite con cuenta

**00:40–01:05 · Chat.** Mostrar el registro y la confirmación del correo sin que se vea el código ni la contraseña. Ya dentro, preguntar por el trámite de prueba elegido.

**Voz:** “Con una cuenta de prueba, le contamos a Baquiano qué trámite necesitamos hacer. El asistente organiza los pasos a partir de las fichas y fuentes oficiales; si algo no está confirmado, nos lo dice.”

**01:05–01:25 · Expediente.** Abrir el expediente y recorrer los requisitos, el estado y el resumen guardado.

**Voz:** “Creamos el expediente y el avance queda guardado para retomarlo después.”

**01:25–01:50 · Foto.** Subir únicamente un archivo claramente ficticio, marcado “SIN VALIDEZ — DATOS DE PRUEBA”. Mostrar el resultado de la revisión sin revelar datos reales.

**Voz:** “Subimos una imagen sintética para revisar un requisito. La revisión ayuda a detectar qué falta; no reemplaza la decisión de la entidad.”

**01:50–02:10 · Kit PDF.** Confirmar la propuesta, abrir el PDF generado y mostrar brevemente la lista de documentos y el canal.

**Voz:** “Con nuestra confirmación, genera un kit para llevar a la ventanilla.”

**02:10–02:35 · Derecho de petición PDF.** Completar solo datos ficticios en el formulario y mostrar el documento final. No abrir el PDF si contiene información personal real.

**Voz:** “También podemos preparar un borrador de derecho de petición. Los datos personales se agregan fuera del modelo; revisamos el documento antes de usarlo.”

**02:35–03:10 · Recordatorio.** Elegir una fecha futura de prueba, confirmar y mostrar que se programó. No dejar el aviso para que llegue a una persona que no autorizó la prueba.

**Voz:** “Por último, confirmamos un aviso para una fecha de prueba. Baquiano lo programa y nos permite agregarlo al calendario. Los correos dependen de que el remitente de SES esté habilitado.”

## 03:10–04:10 · Arquitectura AWS

**Imagen:** mostrar el diagrama de `docs/propuesta-tecnica.md`. Acercar por bloques, sin abrir la consola de AWS.

**Voz:** “La web está publicada en Amplify. Cognito gestiona las cuentas con correo y contraseña. API Gateway protege las rutas privadas y distribuye las solicitudes a Lambdas. El asistente conversacional usa Nova Lite con Guardrails; la revisión de fotos y documentos usa Nova Pro. DynamoDB guarda el expediente y S3 almacena temporalmente las cargas y los PDFs. EventBridge Scheduler ejecuta los avisos; SES envía correo solo cuando queda configurado y autorizado. Polly aporta la voz. La infraestructura se define con CDK.”

## 04:10–04:50 · Impacto y cierre

**Imagen:** abrir la página pública “Impacto”; mostrar solo cifras agregadas. Si no hay datos, conservar el estado vacío; no inventar resultados.

**Voz:** “En Impacto mostramos el avance agregado, sin nombres ni documentos. Baquiano acompaña, organiza y recuerda; no radica por ti ni sustituye a la entidad. Si tienes un trámite pendiente, empecemos paso a paso.”

## Control antes de grabar

- Confirmar que el entorno y la cuenta de prueba funcionan, incluido el correo de confirmación.
- Usar una fecha de recordatorio futura y una dirección de prueba controlada por el equipo.
- Verificar que la foto sea una muestra ficticia y esté marcada “SIN VALIDEZ”.
- No mostrar contraseñas, códigos, datos personales, secretos ni consola de AWS.
- No afirmar que se enviaron correos de SES si el envío de producción aún no está habilitado.
- Mantener la suma de los segmentos en 4:50 y dejar margen para cortes.
