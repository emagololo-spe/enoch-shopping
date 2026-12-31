from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0006_refundrequestevent"),
        ("shipping", "0010_returnrequest_order_item"),
    ]

    operations = [
        migrations.AddField(
            model_name="refundrequest",
            name="return_request",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="refund_request",
                to="shipping.returnrequest",
            ),
        ),
    ]
