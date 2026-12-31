import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("commissions", "0003_commissionentry"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RefundAdjustment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("refund_reference", models.CharField(max_length=180)),
                ("provider_reference", models.CharField(max_length=180)),
                ("evidence_reference", models.CharField(max_length=180)),
                ("reason", models.TextField()),
                ("currency", models.CharField(max_length=3)),
                ("refunded_gross_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("commission_reversal_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("seller_net_reversal_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("idempotency_key", models.CharField(max_length=100, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("commission_entry", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="refund_adjustments", to="commissions.commissionentry",
                )),
                ("processed_by", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="processed_refund_adjustments", to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["commission_entry", "created_at"], name="comm_refund_entry_date_idx"),
                ],
            },
        ),
    ]
