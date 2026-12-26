from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0003_fulfilment_state_and_event_actor"),
    ]

    operations = [
        migrations.AlterField(
            model_name="shipmentevent",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("created", "Order Created"),
                    ("processing", "Processing Started"),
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
