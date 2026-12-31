from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0006_refundrequestevent"),
        ("shipping", "0009_returnrequestevent"),
    ]

    operations = [
        migrations.AddField(
            model_name="returnrequest",
            name="order_item",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="return_requests",
                to="orders.orderitem",
            ),
        ),
    ]
