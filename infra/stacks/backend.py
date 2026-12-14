from aws_cdk import CfnOutput, Duration, RemovalPolicy, SecretValue, Stack
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_bedrock as bedrock
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_scheduler as scheduler
from constructs import Construct

from stacks.datos import DatosStack

RUNTIME_BEDROCK = "us-east-1"
MODELOS = ["amazon.nova-lite-v1:0", "amazon.nova-pro-v1:0"]


class BackendStack(Stack):
    def __init__(
        self, scope: Construct, id: str, *, datos: DatosStack, origenes: list[str],
        remitente: str, url_app: str, usuarios_prueba: list[str] | None = None,
        modelo_vision: str = "amazon.nova-pro-v1:0",
        google_client_id: str = "", dominio_cognito: str = "", **kwargs,
    ) -> None:
        super().__init__(scope, id, **kwargs)

        # --- Guardrail: datos personales anonimizados, pagos/claves bloqueados, sin asesoria legal ---
        guardrail = bedrock.CfnGuardrail(
            self, "Guardrail",
            name="baquiano-guardrail",
            blocked_input_messaging="No puedo procesar ese mensaje. No compartas claves, tarjetas ni cuentas bancarias.",
            blocked_outputs_messaging="No puedo responder eso. Te recomiendo consultar el canal oficial de la entidad.",
            sensitive_information_policy_config=bedrock.CfnGuardrail.SensitiveInformationPolicyConfigProperty(
                pii_entities_config=[
                    *[bedrock.CfnGuardrail.PiiEntityConfigProperty(type=t, action="ANONYMIZE")
                      for t in ("NAME", "EMAIL", "PHONE", "ADDRESS")],
                    *[bedrock.CfnGuardrail.PiiEntityConfigProperty(type=t, action="BLOCK")
                      for t in ("CREDIT_DEBIT_CARD_NUMBER", "CREDIT_DEBIT_CARD_CVV", "PASSWORD", "US_BANK_ACCOUNT_NUMBER", "PIN")],
                ],
                regexes_config=[
                    bedrock.CfnGuardrail.RegexConfigProperty(
                        name="cedula-co", action="ANONYMIZE",
                        pattern=r"\b\d{1,3}(?:[.\s]?\d{3}){2,3}\b",
                        description="Numeros de cedula colombiana con o sin puntos",
                    )
                ],
            ),
            topic_policy_config=bedrock.CfnGuardrail.TopicPolicyConfigProperty(
                topics_config=[
                    bedrock.CfnGuardrail.TopicConfigProperty(
                        name="asesoria-legal-caso", type="DENY",
                        definition="Opinion juridica sobre el caso concreto de la persona: si va a ganar, que demanda poner, como evadir una obligacion.",
                        examples=["Si demando a la EPS, ¿gano?", "¿Cómo evito pagar la multa?"],
                    ),
                    bedrock.CfnGuardrail.TopicConfigProperty(
                        name="pagos-y-claves", type="DENY",
                        definition="Pedir o recibir contrasenas, codigos de verificacion o realizar pagos en nombre de la persona.",
                        examples=["Te doy mi clave de Mi Planilla para que entres", "Paga tú el certificado"],
                    ),
                ]
            ),
            content_policy_config=bedrock.CfnGuardrail.ContentPolicyConfigProperty(
                filters_config=[
                    bedrock.CfnGuardrail.ContentFilterConfigProperty(type=t, input_strength="HIGH", output_strength="HIGH")
                    for t in ("HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT")
                ] + [bedrock.CfnGuardrail.ContentFilterConfigProperty(type="PROMPT_ATTACK", input_strength="MEDIUM", output_strength="NONE")]
            ),
        )
        version = bedrock.CfnGuardrailVersion(self, "GuardrailVersion", guardrail_identifier=guardrail.attr_guardrail_id)

        # --- Cognito ---
        # Con remitente verificado en SES: acceso por codigo de un solo uso al correo.
        # Sin remitente: correo por defecto de Cognito (limite diario) y contrasena.
        # SES en sandbox solo entrega a correos verificados; para jurados se usa el modo invitado.
        pool = cognito.UserPool(
            self, "Usuarios",
            user_pool_name="baquiano",
            feature_plan=cognito.FeaturePlan.ESSENTIALS,
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            sign_in_policy=cognito.SignInPolicy(
                allowed_first_auth_factors=cognito.AllowedFirstAuthFactors(password=True, email_otp=bool(remitente))
            ),
            email=cognito.UserPoolEmail.with_ses(from_email=remitente, from_name="Baquiano")
            if remitente else None,
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=RemovalPolicy.DESTROY,
        )
        # --- Inicio de sesion con Google (federacion de Cognito) ---
        # El client secret de Google vive en Secrets Manager ("baquiano/google-client-secret");
        # nunca en el repositorio ni en el template.
        proveedores = [cognito.UserPoolClientIdentityProvider.COGNITO]
        oauth = None
        google = None
        if google_client_id:
            google = cognito.UserPoolIdentityProviderGoogle(
                self, "Google",
                user_pool=pool,
                client_id=google_client_id,
                client_secret_value=SecretValue.secrets_manager("baquiano/google-client-secret"),
                scopes=["openid", "email", "profile"],
                attribute_mapping=cognito.AttributeMapping(
                    email=cognito.ProviderAttribute.GOOGLE_EMAIL,
                    email_verified=cognito.ProviderAttribute.other("email_verified"),
                    given_name=cognito.ProviderAttribute.GOOGLE_GIVEN_NAME,
                ),
            )
            proveedores.append(cognito.UserPoolClientIdentityProvider.GOOGLE)
            dominio = pool.add_domain(
                "Dominio", cognito_domain=cognito.CognitoDomainOptions(domain_prefix=dominio_cognito or "baquiano-tramites"),
            )
            redirecciones = [o.rstrip("/") + "/" for o in origenes]
            oauth = cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[cognito.OAuthScope.OPENID, cognito.OAuthScope.EMAIL, cognito.OAuthScope.PROFILE],
                callback_urls=redirecciones,
                logout_urls=redirecciones,
            )
            CfnOutput(self, "CognitoDominio", value=f"{dominio.domain_name}.auth.{self.region}.amazoncognito.com")

        cliente = pool.add_client(
            "Web",
            auth_flows=cognito.AuthFlow(user=True, user_srp=True),
            prevent_user_existence_errors=True,
            access_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.days(30),
            supported_identity_providers=proveedores,
            o_auth=oauth,
            disable_o_auth=oauth is None,
        )
        if google is not None:
            cliente.node.add_dependency(google)

        # --- Lambdas ---
        capa = lambda_.LayerVersion(
            self, "Dependencias",
            code=lambda_.Code.from_asset("../build/layer.zip"),
            compatible_runtimes=[lambda_.Runtime.PYTHON_3_12],
            compatible_architectures=[lambda_.Architecture.ARM_64],
        )
        codigo = lambda_.Code.from_asset("../backend", exclude=["tests", "**/__pycache__", "*.ini", "requirements*"])

        grupo = scheduler.CfnScheduleGroup(self, "GrupoRecordatorios", name="baquiano")

        entorno = {
            "TABLA": datos.tabla.table_name,
            "BUCKET_DOCS": datos.docs.bucket_name,
            "BUCKET_AUDIO": datos.audio.bucket_name,
            "BEDROCK_RUNTIME_REGION": RUNTIME_BEDROCK,
            "GUARDRAIL_ID": guardrail.attr_guardrail_id,
            "GUARDRAIL_VERSION": version.attr_version,
            "SCHEDULER_GRUPO": "baquiano",
            "MODELO_VISION": modelo_vision,
            "REMITENTE": remitente,
            "URL_APP": url_app,
            "USUARIOS_PRUEBA": ",".join(usuarios_prueba or []),
            "ORIGEN_PERMITIDO": ",".join(origenes),
            "POWERTOOLS_SERVICE_NAME": "baquiano",
        }

        def funcion(nombre: str, handler: str, memoria: int = 512, timeout: int = 28) -> lambda_.Function:
            return lambda_.Function(
                self, nombre,
                runtime=lambda_.Runtime.PYTHON_3_12,
                architecture=lambda_.Architecture.ARM_64,
                handler=handler,
                code=codigo,
                layers=[capa],
                memory_size=memoria,
                timeout=Duration.seconds(timeout),
                environment=entorno,
                tracing=lambda_.Tracing.ACTIVE,
                log_retention=logs.RetentionDays.TWO_WEEKS,
            )

        fn_chat = funcion("Chat", "baquiano.handlers.chat.handler", memoria=1024)
        fn_api = funcion("FnApi", "baquiano.handlers.api.handler")
        fn_revisor = funcion("Revisor", "baquiano.handlers.revisor.handler", memoria=1024, timeout=90)
        fn_recordatorio = funcion("Recordatorio", "baquiano.handlers.programados.recordatorio", memoria=256)
        fn_barrido = funcion("Barrido", "baquiano.handlers.programados.barrido", memoria=256, timeout=120)
        todas = [fn_chat, fn_api, fn_revisor, fn_recordatorio, fn_barrido]

        rol_scheduler = iam.Role(self, "RolScheduler", assumed_by=iam.ServicePrincipal("scheduler.amazonaws.com"))
        fn_recordatorio.grant_invoke(rol_scheduler)
        for fn in (fn_chat, fn_api):
            fn.add_environment("SCHEDULER_ROL_ARN", rol_scheduler.role_arn)
            fn.add_environment("RECORDATORIO_FN_ARN", fn_recordatorio.function_arn)
        fn_api.add_environment("REVISOR_FN_NAME", fn_revisor.function_name)

        # --- Permisos minimos ---
        for fn in todas:
            datos.tabla.grant_read_write_data(fn)
        datos.docs.grant_read_write(fn_api)
        datos.docs.grant_put(fn_chat)
        datos.docs.grant_read(fn_chat)
        datos.docs.grant_read_write(fn_revisor)
        datos.docs.grant_delete(fn_revisor)
        datos.docs.grant_delete(fn_api)
        datos.audio.grant_read_write(fn_api)
        fn_revisor.grant_invoke(fn_api)

        modelos_arn = [f"arn:aws:bedrock:{RUNTIME_BEDROCK}::foundation-model/{m}" for m in MODELOS]
        for fn in (fn_chat, fn_revisor):
            fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock:InvokeModel"], resources=modelos_arn))
            fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock:ApplyGuardrail"], resources=[guardrail.attr_guardrail_arn]))
        for fn in (fn_chat, fn_api):
            fn.add_to_role_policy(iam.PolicyStatement(
                actions=["scheduler:CreateSchedule", "scheduler:DeleteSchedule"],
                resources=[f"arn:aws:scheduler:{self.region}:{self.account}:schedule/baquiano/*"],
            ))
            fn.add_to_role_policy(iam.PolicyStatement(actions=["iam:PassRole"], resources=[rol_scheduler.role_arn]))
        fn_api.add_to_role_policy(iam.PolicyStatement(actions=["polly:SynthesizeSpeech"], resources=["*"]))
        if remitente:
            for fn in (fn_recordatorio, fn_barrido):
                fn.add_to_role_policy(iam.PolicyStatement(
                    actions=["ses:SendEmail"],
                    resources=[f"arn:aws:ses:{self.region}:{self.account}:identity/*"],
                ))

        events.Rule(
            self, "BarridoDiario",
            schedule=events.Schedule.cron(minute="0", hour="13"),  # 8:00 Bogota
            targets=[targets.LambdaFunction(fn_barrido)],
        )

        # --- API REST ---
        api = apigw.RestApi(
            self, "Api",
            rest_api_name="baquiano",
            deploy_options=apigw.StageOptions(
                stage_name="v1", throttling_rate_limit=20, throttling_burst_limit=40,
                tracing_enabled=True, metrics_enabled=True,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=origenes, allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                allow_headers=["Content-Type", "Authorization"],
            ),
        )
        auth = apigw.CognitoUserPoolsAuthorizer(self, "Autorizador", cognito_user_pools=[pool])
        privado = {"authorizer": auth, "authorization_type": apigw.AuthorizationType.COGNITO}
        int_chat = apigw.LambdaIntegration(fn_chat)
        int_api = apigw.LambdaIntegration(fn_api)

        chat = api.root.add_resource("chat")
        chat.add_method("POST", int_chat, **privado)
        chat.add_resource("invitado").add_method("POST", int_chat)

        for ruta in ("impacto", "tramites"):
            api.root.add_resource(ruta).add_method("GET", int_api)
        api.root.add_resource("voz").add_method("POST", int_api)
        perfil = api.root.add_resource("perfil")
        perfil.add_method("GET", int_api, **privado)
        perfil.add_method("PUT", int_api, **privado)
        api.root.add_resource("me").add_method("DELETE", int_api, **privado)

        exps = api.root.add_resource("expedientes")
        exps.add_method("GET", int_api, **privado)
        exp = exps.add_resource("{expId}")
        exp.add_method("GET", int_api, **privado)
        exp.add_resource("documentos").add_method("POST", int_api, **privado)
        revs = exp.add_resource("revisiones")
        revs.add_method("POST", int_api, **privado)
        revs.add_resource("{docId}").add_method("GET", int_api, **privado)
        exp.add_resource("confirmaciones").add_method("POST", int_api, **privado)

        self.funciones = todas
        self.api = api

        CfnOutput(self, "ApiUrl", value=api.url)
        CfnOutput(self, "UserPoolId", value=pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=cliente.user_pool_client_id)
        CfnOutput(self, "GuardrailId", value=guardrail.attr_guardrail_id)
