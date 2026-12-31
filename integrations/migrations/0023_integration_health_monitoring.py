from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0022_integration_release_gate"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="integrationconnection",
            name="health_status",
            field=models.CharField(choices=[("unknown", "Not yet checked"), ("healthy", "Healthy"), ("degraded", "Degraded")], default="unknown", max_length=16),
        ),
        migrations.AddField(
            model_name="integrationconnection",
            name="last_health_check_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="integrationconnection",
            name="consecutive_health_failures",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="integrationconnection",
            name="last_health_error_code",
            field=models.CharField(blank=True, max_length=48),
        ),
        migrations.CreateModel(
            name="IntegrationHealthEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("outcome", models.CharField(choices=[("success", "Successful check"), ("failure", "Failed check")], max_length=12)),
                ("source", models.CharField(choices=[("adapter", "Provider adapter"), ("manual", "Authorised manual check")], max_length=12)),
                ("error_code", models.CharField(blank=True, max_length=48)),
                ("checked_at", models.DateTimeField(auto_now_add=True)),
                ("checked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="integration_health_checks", to=settings.AUTH_USER_MODEL)),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="health_events", to="integrations.integrationconnection")),
            ],
            options={"ordering": ("-checked_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="integrationhealthevent",
            index=models.Index(fields=["connection", "checked_at"], name="int_health_conn_date_idx"),
        ),
    ]
