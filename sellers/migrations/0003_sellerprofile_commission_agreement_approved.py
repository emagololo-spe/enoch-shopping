# Generated for seller commission agreement approval.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0002_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="sellerprofile",
            name="commission_agreement_approved",
            field=models.BooleanField(
                default=False,
                help_text="Only enable after the seller has accepted the recorded commission rate.",
            ),
        ),
    ]
