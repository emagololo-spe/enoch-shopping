import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="IncomeRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("description", models.CharField(max_length=240)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0.01"))])),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("income_date", models.DateField()),
                ("source_reference", models.CharField(max_length=180)),
                ("evidence_reference", models.CharField(blank=True, max_length=180)),
                ("status", models.CharField(choices=[("recorded", "Recorded — awaiting verification"), ("verified", "Verified"), ("rejected", "Rejected")], default="recorded", max_length=12)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("verification_note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("division", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="income_records", to="group_finance.businessdivision")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="recorded_etg_income", to=settings.AUTH_USER_MODEL)),
                ("verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="verified_etg_income", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-income_date", "-created_at"],
                "indexes": [models.Index(fields=["division", "status", "currency", "income_date"], name="etg_income_div_status_idx")],
                "constraints": [models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="etg_income_positive_amount")],
            },
        ),
    ]
