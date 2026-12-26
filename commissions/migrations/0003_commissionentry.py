# Generated for immutable order-item commission snapshots.
import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("commissions", "0002_alter_commission_commission_rate"),
        ("orders", "0002_initial"),
        ("sellers", "0003_sellerprofile_commission_agreement_approved"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CommissionEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("order_reference", models.CharField(max_length=100)),
                ("currency", models.CharField(max_length=3)),
                ("gross_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("commission_rate", models.DecimalField(
                    decimal_places=2,
                    max_digits=5,
                    validators=[
                        django.core.validators.MinValueValidator(Decimal("0.00")),
                        django.core.validators.MaxValueValidator(Decimal("100.00")),
                    ],
                )),
                ("commission_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("seller_net_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("eligibility_event", models.CharField(max_length=24, choices=[
                    ("payment_confirmed", "Verified payment"),
                    ("cod_delivered", "Cash-on-delivery delivered"),
                ])),
                ("idempotency_key", models.CharField(max_length=100, unique=True)),
                ("status", models.CharField(max_length=12, choices=[
                    ("pending", "Pending review"),
                    ("approved", "Approved for payout review"),
                ], default="pending")),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name="approved_commission_entries", to=settings.AUTH_USER_MODEL,
                )),
                ("buyer", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="commission_entries_as_buyer", to=settings.AUTH_USER_MODEL,
                )),
                ("order_item", models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="commission_entry", to="orders.orderitem",
                )),
                ("seller", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="commission_entries", to="sellers.sellerprofile",
                )),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["seller", "status"], name="comm_entry_seller_status_idx"),
                    models.Index(fields=["order_reference"], name="comm_entry_order_ref_idx"),
                ],
            },
        ),
    ]
