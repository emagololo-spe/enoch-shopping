import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0005_stockreservation"),
        ("sellers", "0006_sellerpayoutevent"),
        ("shipping", "0005_shipmentlocation_processing_choice"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerItemFulfilment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[
                    ("pending", "Pending acceptance"),
                    ("accepted", "Accepted"),
                    ("preparing", "Preparing"),
                    ("ready", "Ready for handover"),
                    ("handed_over", "Handed to fulfilment team"),
                ], default="pending", max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("order_item", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="seller_fulfilment", to="orders.orderitem")),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="item_fulfilments", to="sellers.sellerprofile")),
            ],
            options={"ordering": ["-created_at", "pk"]},
        ),
        migrations.AddIndex(
            model_name="selleritemfulfilment",
            index=models.Index(fields=["seller", "status"], name="shipping_seller_item_status_idx"),
        ),
        migrations.CreateModel(
            name="SellerItemFulfilmentEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("previous_status", models.CharField(blank=True, max_length=16)),
                ("new_status", models.CharField(max_length=16)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_item_fulfilment_events", to=settings.AUTH_USER_MODEL)),
                ("fulfilment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.selleritemfulfilment")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
