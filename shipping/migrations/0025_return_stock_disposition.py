import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0023_delivery_leg_source_constraint"),
        ("shipping", "0024_courier_earning_ledger"),
        ("shipping", "0020_rebuild_delivery_cost_allocation_review_constraint"),
        ("catalog", "0009_stockmovement_return_restock_choice"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReturnStockDisposition",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("decision", models.CharField(
                    choices=[
                        ("resalable", "Resalable — return to available stock"),
                        ("damaged", "Damaged — do not restock"),
                        ("not_restockable", "Not restockable"),
                    ],
                    max_length=20,
                )),
                ("quantity", models.PositiveIntegerField()),
                ("condition_notes", models.TextField()),
                ("review_note", models.CharField(max_length=500)),
                ("idempotency_key", models.UUIDField(default=uuid.uuid4, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("inspected_by", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="return_stock_inspections",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("reviewed_by", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="reviewed_return_stock_dispositions",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("return_request", models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="stock_disposition",
                    to="shipping.returnrequest",
                )),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddConstraint(
            model_name="returnstockdisposition",
            constraint=models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="shipping_return_disposition_qty_positive",
            ),
        ),
    ]
