from aws_cdk import Duration, Stack
from aws_cdk import aws_budgets as budgets
from aws_cdk import aws_cloudwatch as cw
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subs
from constructs import Construct

from stacks.backend import BackendStack


class ObservabilidadStack(Stack):
    def __init__(self, scope: Construct, id: str, *, backend: BackendStack, correo_alertas: str, **kwargs) -> None:
        super().__init__(scope, id, **kwargs)

        tema = sns.Topic(self, "Alertas")
        if correo_alertas:
            tema.add_subscription(subs.EmailSubscription(correo_alertas))
        accion = cw_actions.SnsAction(tema)

        tablero = cw.Dashboard(self, "Tablero", dashboard_name="baquiano")
        for fn in backend.funciones:
            errores = fn.metric_errors(period=Duration.minutes(5))
            alarma = cw.Alarm(
                self, f"Errores{fn.node.id}", metric=errores, threshold=3, evaluation_periods=1,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            )
            alarma.add_alarm_action(accion)
            tablero.add_widgets(cw.GraphWidget(
                title=fn.node.id, left=[fn.metric_invocations(), errores], right=[fn.metric_duration()], width=8,
            ))

        api5xx = backend.api.metric_server_error(period=Duration.minutes(5))
        cw.Alarm(self, "Api5xx", metric=api5xx, threshold=5, evaluation_periods=1,
                 treat_missing_data=cw.TreatMissingData.NOT_BREACHING).add_alarm_action(accion)

        if correo_alertas:
            budgets.CfnBudget(
                self, "Presupuesto",
                budget=budgets.CfnBudget.BudgetDataProperty(
                    budget_name="baquiano-mensual", budget_type="COST", time_unit="MONTHLY",
                    budget_limit=budgets.CfnBudget.SpendProperty(amount=10, unit="USD"),
                ),
                notifications_with_subscribers=[
                    budgets.CfnBudget.NotificationWithSubscribersProperty(
                        notification=budgets.CfnBudget.NotificationProperty(
                            notification_type=tipo, comparison_operator="GREATER_THAN", threshold=umbral,
                        ),
                        subscribers=[budgets.CfnBudget.SubscriberProperty(subscription_type="EMAIL", address=correo_alertas)],
                    )
                    for tipo, umbral in (("ACTUAL", 50), ("FORECASTED", 100))
                ],
            )
