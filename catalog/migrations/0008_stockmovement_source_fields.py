from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0007_inventorycountsubmission"),
    ]

    operations = [
        migrations.AddField(
            model_name="stockmovement",
            name="movement_type",
            field=models.CharField(
                choices=[
                    ("seller_adjustment", "Seller adjustment"),
                    ("count_reconciliation", "Approved count reconciliation"),
                    ("order_reserved", "Order stock reserved"),
                    ("reservation_released", "Reservation released"),
                ],
                default="seller_adjustment",
                max_length=24,
            ),
        ),
        migrations.AddField(
            model_name="stockmovement",
            name="source_reference",
            field=models.CharField(blank=True, db_index=True, max_length=100),
        ),
    ]
