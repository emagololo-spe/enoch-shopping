# Generated for seller payout requests, review and settlement audit.
import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0003_sellerprofile_commission_agreement_approved"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="sellerpayout",
            name="payout_method",
            field=models.CharField(default="manual", max_length=32),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="destination_reference",
            field=models.CharField(blank=True, help_text="Masked account/mobile-money reference only; never store PINs or full credentials.", max_length=180),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="idempotency_key",
            field=models.CharField(default=uuid.uuid4, editable=False, max_length=100, unique=True),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="rejection_reason",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="settlement_evidence_reference",
            field=models.CharField(blank=True, max_length=180),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="settled_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="reviewed_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_seller_payouts", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="sellerpayout",
            name="settled_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="settled_seller_payouts", to=settings.AUTH_USER_MODEL),
        ),
    ]
