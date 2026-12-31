# Generated for shipment-bound customer QR and OTP verification.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0010_returnrequest_order_item"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ShipmentVerificationChallenge",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("purpose", models.CharField(choices=[("collection", "Customer collection"), ("delivery", "Delivery confirmation")], max_length=16)),
                ("code_hash", models.CharField(max_length=64)),
                ("destination_hint", models.CharField(blank=True, max_length=160)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("issued_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shipment_verification_challenges_issued", to=settings.AUTH_USER_MODEL)),
                ("shipment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="verification_challenges", to="shipping.shipment")),
            ],
            options={"ordering": ["-created_at"], "indexes": [models.Index(fields=["shipment", "purpose", "created_at"], name="ship_verify_scope_idx")]},
        ),
        migrations.CreateModel(
            name="ShipmentVerificationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("purpose", models.CharField(choices=[("collection", "Customer collection"), ("delivery", "Delivery confirmation")], max_length=16)),
                ("result", models.CharField(choices=[("verified", "Verified"), ("rejected", "Rejected")], max_length=16)),
                ("detail", models.CharField(blank=True, max_length=160)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shipment_verification_events", to=settings.AUTH_USER_MODEL)),
                ("challenge", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.shipmentverificationchallenge")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
