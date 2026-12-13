from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_s3 as s3
from constructs import Construct


class DatosStack(Stack):
    def __init__(self, scope: Construct, id: str, *, origenes: list[str], **kwargs) -> None:
        super().__init__(scope, id, **kwargs)

        self.tabla = ddb.TableV2(
            self, "Tabla",
            table_name="baquiano",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing=ddb.Billing.on_demand(),
            time_to_live_attribute="expiraEn",
            global_secondary_indexes=[
                ddb.GlobalSecondaryIndexPropsV2(
                    index_name="gsi1",
                    partition_key=ddb.Attribute(name="gsi1pk", type=ddb.AttributeType.STRING),
                    sort_key=ddb.Attribute(name="gsi1sk", type=ddb.AttributeType.STRING),
                )
            ],
            # Para el hackathon se puede destruir y recrear; en produccion: RETAIN + PITR.
            removal_policy=RemovalPolicy.DESTROY,
        )

        cors = [
            s3.CorsRule(
                allowed_methods=[s3.HttpMethods.POST, s3.HttpMethods.GET],
                allowed_origins=origenes,
                allowed_headers=["*"],
                max_age=3000,
            )
        ]

        self.docs = s3.Bucket(
            self, "Docs",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            cors=cors,
            lifecycle_rules=[
                s3.LifecycleRule(id="fotos-24h", prefix="uploads/", expiration=Duration.days(1)),
                s3.LifecycleRule(id="pdf-30d", prefix="pdf/", expiration=Duration.days(30)),
            ],
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        self.audio = s3.Bucket(
            self, "Audio",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            cors=cors,
            lifecycle_rules=[s3.LifecycleRule(id="audio-30d", expiration=Duration.days(30))],
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
