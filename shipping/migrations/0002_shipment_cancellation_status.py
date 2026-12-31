from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="shipment",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("picked_up", "Picked up"),
                    ("in_transit", "In transit"),
                    ("out_for_delivery", "Out for delivery"),
                    ("delivered", "Delivered"),
                    ("returned", "Returned"),
                    ("cancelled", "Cancelled"),
                ],
                default="pending",
                max_length=30,
            ),
        ),
        migrations.AlterField(
            model_name="shipmentevent",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("created", "Order Created"),
                    ("picked_up", "Picked Up"),
                    ("departure", "Departed"),
                    ("arrival", "Arrived"),
                    ("out_for_delivery", "Out for Delivery"),
                    ("attempted_delivery", "Delivery Attempted"),
                    ("delivered", "Delivered"),
                    ("exception", "Exception"),
                    ("returned", "Returned"),
                    ("lost", "Lost"),
                    ("cancelled", "Cancelled"),
                ],
                max_length=30,
            ),
        ),
    ]
