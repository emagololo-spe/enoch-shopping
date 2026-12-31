from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ("shipping", "0006_seller_item_fulfilment"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryProof",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("recipient_name", models.CharField(max_length=120)),
                ("method", models.CharField(choices=[("recipient", "Received by customer"), ("authorised_person", "Received by authorised person"), ("safe_place", "Left at agreed safe place")], max_length=24)),
                ("delivery_note", models.CharField(blank=True, max_length=1000)),
                ("recorded_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_proofs_recorded", to=settings.AUTH_USER_MODEL)),
                ("shipment", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_proof", to="shipping.shipment")),
            ],
        ),
    ]
