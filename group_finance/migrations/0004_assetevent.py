import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from decimal import Decimal


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0003_assetrecord"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AssetEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("custody_transfer", "Custody transfer"), ("maintenance", "Maintenance"), ("condition_review", "Condition review"), ("disposal_request", "Disposal request")], max_length=24)),
                ("event_date", models.DateField()),
                ("description", models.TextField()),
                ("previous_custodian", models.CharField(blank=True, max_length=160)),
                ("new_custodian", models.CharField(blank=True, max_length=160)),
                ("previous_location", models.CharField(blank=True, max_length=180)),
                ("new_location", models.CharField(blank=True, max_length=180)),
                ("condition", models.CharField(blank=True, choices=[("new", "New"), ("good", "Good"), ("fair", "Fair"), ("poor", "Poor"), ("damaged", "Damaged")], max_length=12)),
                ("service_provider", models.CharField(blank=True, max_length=180)),
                ("cost", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True, validators=[django.core.validators.MinValueValidator(Decimal("0.00"))])),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("source_reference", models.CharField(max_length=180)),
                ("evidence_reference", models.CharField(max_length=180)),
                ("status", models.CharField(choices=[("pending", "Pending independent review"), ("approved", "Approved"), ("rejected", "Rejected")], default="pending", max_length=12)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="group_finance.assetrecord")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_etg_asset_events", to=settings.AUTH_USER_MODEL)),
                ("submitted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="submitted_etg_asset_events", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-event_date", "-created_at"],
                "indexes": [
                    models.Index(fields=["asset", "event_type", "event_date"], name="etg_asset_event_type_idx"),
                    models.Index(fields=["status", "event_date"], name="etg_asset_event_status_idx"),
                ],
                "constraints": [models.CheckConstraint(condition=models.Q(cost__isnull=True) | models.Q(cost__gte=0), name="etg_asset_event_nonnegative_cost")],
            },
        ),
    ]
