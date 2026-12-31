from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("advertising", "0002_campaign_billing"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="adcampaigninvoice",
            constraint=models.UniqueConstraint(
                fields=("payment_reference",),
                condition=Q(status="paid") & ~Q(payment_reference=""),
                name="unique_paid_ad_payment_reference",
            ),
        ),
    ]
