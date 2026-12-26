from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0008_one_active_marketplace_map"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AccountingPeriod",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=32, unique=True)),
                ("name", models.CharField(max_length=120)),
                ("start_date", models.DateField()),
                ("end_date", models.DateField()),
                ("status", models.CharField(choices=[("open", "Open"), ("closed", "Closed")], default="open", max_length=8)),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("closed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="closed_etg_accounting_periods", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_etg_accounting_periods", to=settings.AUTH_USER_MODEL)),
                ("retained_earnings_account", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="accounting_period_closures", to="group_finance.ledgeraccount")),
            ],
            options={
                "ordering": ["-start_date", "code"],
                "indexes": [models.Index(fields=["status", "start_date", "end_date"], name="etg_period_status_dates_idx")],
                "constraints": [models.CheckConstraint(condition=models.Q(end_date__gte=models.F("start_date")), name="etg_period_valid_dates")],
            },
        ),
    ]
