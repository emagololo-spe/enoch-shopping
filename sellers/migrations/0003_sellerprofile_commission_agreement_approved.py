# Generated for seller commission agreement approval and evidence reference.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0002_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="sellerprofile",
            name="commission_agreement_reference",
            field=models.CharField(
                blank=True,
                help_text="Reference to the seller-accepted commission agreement or signed document.",
                max_length=180,
            ),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="commission_agreement_approved",
            field=models.BooleanField(
                default=False,
                help_text="Only enable after the seller has accepted the recorded commission rate.",
            ),
        ),
    ]
