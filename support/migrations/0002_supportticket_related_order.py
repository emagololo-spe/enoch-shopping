from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("support", "0001_initial"),
        ("orders", "0010_refund_dispute_response_deadline"),
    ]

    operations = [
        migrations.AddField(
            model_name="supportticket",
            name="related_order",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="support_tickets", to="orders.order",
            ),
        ),
    ]
