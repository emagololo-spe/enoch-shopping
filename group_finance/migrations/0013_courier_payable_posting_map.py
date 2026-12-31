from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0012_delivery_fee_posting_map"),
    ]

    operations = [
        migrations.CreateModel(
            name="CourierPayablePostingMap",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("is_active", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("clearing_asset_account", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="courier_clearing_maps", to="group_finance.ledgeraccount",
                )),
                ("courier_expense_account", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="courier_expense_maps", to="group_finance.ledgeraccount",
                )),
                ("courier_payable_account", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="courier_payable_maps", to="group_finance.ledgeraccount",
                )),
            ],
        ),
        migrations.AddConstraint(
            model_name="courierpayablepostingmap",
            constraint=models.UniqueConstraint(
                condition=models.Q(("is_active", True)),
                fields=("is_active",),
                name="etg_one_active_courier_map",
            ),
        ),
    ]
