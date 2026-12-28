from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0008_seller_payout_destination"),
    ]

    operations = [
        migrations.AddField(
            model_name="sellerpayout",
            name="destination_verified_at",
            field=models.DateTimeField(
                blank=True,
                help_text="Snapshot of Finance verification time; re-verification invalidates this payout request.",
                null=True,
            ),
        ),
    ]
