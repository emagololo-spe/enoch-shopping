from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0021_integration_request_reviews"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="IntegrationReleaseGate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("draft", "Draft"), ("ready_for_staging", "Ready for isolated staging"), ("blocked", "Blocked")], default="draft", max_length=24)),
                ("sandbox_tested", models.BooleanField(default=False)),
                ("contract_tests_passed", models.BooleanField(default=False)),
                ("credentials_in_secret_manager", models.BooleanField(default=False)),
                ("callback_authentication_verified", models.BooleanField(default=False)),
                ("replay_protection_verified", models.BooleanField(default=False)),
                ("least_privilege_verified", models.BooleanField(default=False)),
                ("privacy_review_completed", models.BooleanField(default=False)),
                ("monitoring_and_alerts_configured", models.BooleanField(default=False)),
                ("rollback_plan_tested", models.BooleanField(default=False)),
                ("reconciliation_plan_verified", models.BooleanField(default=False)),
                ("evidence_summary", models.CharField(blank=True, max_length=2000)),
                ("evidence_url", models.URLField(blank=True)),
                ("assessed_at", models.DateTimeField(auto_now=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assessed_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_integration_release_assessments", to=settings.AUTH_USER_MODEL)),
                ("request", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="release_gate", to="integrations.integrationrequest")),
            ],
            options={"ordering": ("-assessed_at", "-pk")},
        ),
        migrations.CreateModel(
            name="IntegrationReleaseGateEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=32)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_integration_release_events", to=settings.AUTH_USER_MODEL)),
                ("gate", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="integrations.integrationreleasegate")),
            ],
            options={"ordering": ("created_at", "pk")},
        ),
    ]
