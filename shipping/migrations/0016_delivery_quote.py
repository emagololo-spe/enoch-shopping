# Immutable snapshots for customer delivery quotes.
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0015_delivery_tariff"),
        ("sellers", "0007_seller_store_gps_location"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryQuote",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reference", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("distance_km", models.DecimalField(decimal_places=3, max_digits=10)),
                ("duration_seconds", models.PositiveIntegerField(blank=True, null=True)),
                ("currency", models.CharField(max_length=3)),
                ("fee", models.DecimalField(decimal_places=2, max_digits=14)),
                ("routing_provider", models.CharField(max_length=40)),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="enock_delivery_quotes", to=settings.AUTH_USER_MODEL)),
                ("delivery_location", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_quotes", to="shipping.customerdeliverylocation")),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_quotes", to="sellers.sellerprofile")),
                ("tariff", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_quotes", to="shipping.deliverytariff")),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddIndex(
            model_name="deliveryquote",
            index=models.Index(fields=["customer", "expires_at"], name="ship_quote_customer_exp_idx"),
        ),
    ]
