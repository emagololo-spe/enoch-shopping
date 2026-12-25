import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("commissions", "0006_rename_refund_adjustment_index"),
        ("orders", "0002_refundrequest"),
    ]

    operations = [
        migrations.AddField(
            model_name="refundadjustment",
            name="refund_request",
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="confirmed_adjustment", to="orders.refundrequest"),
        ),
    ]
