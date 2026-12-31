import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("ai_assistant", "0002_aidataconsent"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentGatewayAuditEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("action", models.CharField(max_length=80)),
                ("outcome", models.CharField(choices=[("success", "Success"), ("rejected", "Rejected"), ("error", "Error")], max_length=12)),
                ("response_status", models.PositiveSmallIntegerField()),
                ("result_count", models.PositiveSmallIntegerField(default=0)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="etg_agent_gateway_events", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-occurred_at", "-pk"),
                "indexes": [
                    models.Index(fields=["actor", "-occurred_at"], name="etg_agent_actor_time"),
                    models.Index(fields=["action", "-occurred_at"], name="etg_agent_action_time"),
                ],
            },
        ),
    ]
