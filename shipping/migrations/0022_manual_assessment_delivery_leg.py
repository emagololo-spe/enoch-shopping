import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0021_manual_delivery_assessment"),
    ]

    operations = [
        migrations.AlterField(
            model_name="orderdeliveryleg",
            name="quote",
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="order_delivery_leg", to="shipping.deliveryquote"),
        ),
        migrations.AddField(
            model_name="orderdeliveryleg",
            name="manual_assessment",
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="order_delivery_leg", to="shipping.manualdeliveryassessment"),
        ),
        migrations.AlterField(
            model_name="orderdeliveryleg",
            name="distance_km",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=10, null=True),
        ),
    ]
