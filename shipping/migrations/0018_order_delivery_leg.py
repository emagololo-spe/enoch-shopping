# Immutable per-seller delivery charges attached to an order.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0017_delivery_quote_snapshots"),
        ("orders", "0007_refundrequest_return_request"),
        ("sellers", "0007_seller_store_gps_location"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderDeliveryLeg",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("currency", models.CharField(max_length=3)),
                ("distance_km", models.DecimalField(decimal_places=3, max_digits=10)),
                ("fee", models.DecimalField(decimal_places=2, max_digits=14)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_legs", to="orders.order")),
                ("quote", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="order_delivery_leg", to="shipping.deliveryquote")),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="order_delivery_legs", to="sellers.sellerprofile")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.AddConstraint(
            model_name="orderdeliveryleg",
            constraint=models.UniqueConstraint(fields=("order", "seller"), name="ship_order_seller_delivery_once"),
        ),
    ]
