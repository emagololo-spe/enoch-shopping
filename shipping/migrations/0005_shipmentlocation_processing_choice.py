from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0004_processing_event_type"),
    ]

    operations = [
        migrations.AlterField(
            model_name="shipmentlocation",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("processing", "Processing"),
                    ("picked_up", "Picked up"),
                    ("in_transit", "In transit"),
                    ("out_for_delivery", "Out for delivery"),
                    ("delivered", "Delivered"),
                    ("returned", "Returned"),
                    ("cancelled", "Cancelled"),
                ],
                default="in_transit",
                max_length=30,
            ),
        ),
    ]
