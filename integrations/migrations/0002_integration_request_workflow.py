from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0001_initial"),
        ("users", "0012_etg_product_owner_appointments"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="IntegrationRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_slug", models.SlugField(db_index=True, max_length=80)),
                ("capability_name", models.CharField(max_length=120)),
                ("purpose", models.CharField(max_length=1000)),
                ("provider_name", models.CharField(max_length=160)),
                ("documentation_url", models.URLField(blank=True)),
                ("data_classification", models.CharField(max_length=20)),
                ("requested_scopes", models.JSONField(blank=True, default=list)),
                ("risk_flags", models.JSONField(blank=True, default=list)),
                ("data_fields", models.CharField(max_length=1500)),
                ("auth_summary", models.CharField(max_length=1500)),
                ("audit_summary", models.CharField(max_length=1500)),
                ("failure_summary", models.CharField(max_length=1500)),
                ("test_evidence_summary", models.CharField(max_length=1500)),
                ("requires_security_review", models.BooleanField(default=False)),
                ("requires_finance_compliance_review", models.BooleanField(default=False)),
                ("status", models.CharField(choices=[("submitted", "Submitted"), ("in_review", "In review"), ("changes_requested", "Changes requested"), ("recommended", "Recommended for Group Owner decision"), ("approved", "Approved (not activated)"), ("rejected", "Rejected"), ("withdrawn", "Withdrawn")], db_index=True, default="submitted", max_length=24)),
                ("decision_note", models.CharField(blank=True, max_length=1000)),
                ("submitted_at", models.DateTimeField(auto_now_add=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assigned_reviewer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="assigned_etg_integration_reviews", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_integration_requests", to=settings.AUTH_USER_MODEL)),
                ("decision_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="decided_etg_integration_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-submitted_at", "-pk")},
        ),
        migrations.CreateModel(
            name="IntegrationRequestEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=32)),
                ("from_status", models.CharField(blank=True, max_length=24)),
                ("to_status", models.CharField(max_length=24)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="etg_integration_request_events", to=settings.AUTH_USER_MODEL)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="integrations.integrationrequest")),
            ],
            options={"ordering": ("created_at", "pk")},
        ),
        migrations.AddConstraint(
            model_name="integrationrequest",
            constraint=models.UniqueConstraint(condition=models.Q(("status", "rejected"), _negated=True) & models.Q(("status", "withdrawn"), _negated=True), fields=("product_slug", "capability_name"), name="etg_active_capability_request_uniq"),
        ),
        migrations.AddIndex(
            model_name="integrationrequest",
            index=models.Index(fields=["status", "submitted_at"], name="etg_int_req_status_idx"),
        ),
    ]
