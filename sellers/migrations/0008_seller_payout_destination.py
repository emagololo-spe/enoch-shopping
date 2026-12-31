from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0007_seller_store_gps_location"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerPayoutDestination",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("method", models.CharField(choices=[("mobile_money", "Mobile money"), ("bank", "Bank account")], max_length=20)),
                ("provider_name", models.CharField(max_length=80)),
                ("masked_destination", models.CharField(max_length=80, help_text="Masked display only, e.g. +256 7** *** 1234 or account ending 1234.")),
                ("provider_recipient_reference", models.CharField(blank=True, max_length=180, help_text="Opaque provider-issued recipient token; never a PIN, OTP or full account number.")),
                ("status", models.CharField(choices=[("pending", "Pending Finance verification"), ("verified", "Verified"), ("rejected", "Rejected")], default="pending", max_length=12)),
                ("verification_evidence_reference", models.CharField(blank=True, max_length=180)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("seller", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="payout_destination", to="sellers.sellerprofile")),
                ("verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="verified_seller_payout_destinations", to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
