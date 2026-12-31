from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0008_stockmovement_source_fields"),
    ]

    operations = [
        migrations.AlterField(
            model_name="stockmovement",
            name="movement_type",
            field=models.CharField(
                choices=[
                    ("seller_adjustment", "Seller adjustment"),
                    ("count_reconciliation", "Approved count reconciliation"),
                    ("order_reserved", "Order stock reserved"),
                    ("reservation_released", "Reservation released"),
                    ("return_restock", "Approved return restock"),
                ],
                default="seller_adjustment",
                max_length=24,
            ),
        ),
    ]
