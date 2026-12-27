import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0011_staff_payroll"),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryFeePostingMap",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("is_active", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("clearing_asset_account", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="delivery_fee_clearing_maps",
                    to="group_finance.ledgeraccount",
                )),
                ("delivery_income_account", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="delivery_fee_income_maps",
                    to="group_finance.ledgeraccount",
                )),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("is_active", True)),
                        fields=("is_active",),
                        name="etg_one_active_delivery_fee_map",
                    ),
                ],
            },
        ),
    ]
