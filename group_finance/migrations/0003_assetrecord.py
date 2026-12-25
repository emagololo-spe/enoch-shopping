import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from decimal import Decimal


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0002_incomerecord"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AssetRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("asset_tag", models.CharField(max_length=64, unique=True)),
                ("asset_type", models.CharField(max_length=100)),
                ("name", models.CharField(max_length=180)),
                ("description", models.TextField(blank=True)),
                ("manufacturer", models.CharField(blank=True, max_length=120)),
                ("model_number", models.CharField(blank=True, max_length=120)),
                ("serial_number", models.CharField(blank=True, max_length=160)),
                ("acquired_on", models.DateField()),
                ("acquisition_cost", models.DecimalField(decimal_places=2, max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0.00"))])),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("condition", models.CharField(choices=[("new", "New"), ("good", "Good"), ("fair", "Fair"), ("poor", "Poor"), ("damaged", "Damaged")], default="good", max_length=12)),
                ("location", models.CharField(blank=True, max_length=180)),
                ("custodian_name", models.CharField(blank=True, max_length=160)),
                ("source_reference", models.CharField(max_length=180)),
                ("evidence_reference", models.CharField(max_length=180)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("division", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assets", to="group_finance.businessdivision")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="recorded_etg_assets", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["division__name", "asset_tag"],
                "indexes": [
                    models.Index(fields=["division", "condition"], name="etg_asset_div_cond_idx"),
                    models.Index(fields=["asset_type", "acquired_on"], name="etg_asset_type_date_idx"),
                ],
                "constraints": [models.CheckConstraint(condition=models.Q(("acquisition_cost__gte", 0)), name="etg_asset_nonnegative_cost")],
            },
        ),
    ]
