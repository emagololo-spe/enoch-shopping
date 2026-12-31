# Owner-controlled delivery pricing policy foundation.
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0014_customer_delivery_location"),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryTariff",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("base_fee", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("rate_per_km", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("minimum_fee", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("max_service_distance_km", models.DecimalField(decimal_places=3, max_digits=9)),
                ("effective_from", models.DateField(default=django.utils.timezone.localdate)),
                ("effective_until", models.DateField(blank=True, null=True)),
                ("active", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("zone", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="delivery_tariffs", to="shipping.shippingzone")),
            ],
            options={"ordering": ["-effective_from", "name"]},
        ),
        migrations.AddConstraint(
            model_name="deliverytariff",
            constraint=models.CheckConstraint(condition=models.Q(("base_fee__gte", 0)), name="ship_tariff_base_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="deliverytariff",
            constraint=models.CheckConstraint(condition=models.Q(("rate_per_km__gte", 0)), name="ship_tariff_rate_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="deliverytariff",
            constraint=models.CheckConstraint(condition=models.Q(("minimum_fee__gte", 0)), name="ship_tariff_min_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="deliverytariff",
            constraint=models.CheckConstraint(condition=models.Q(("max_service_distance_km__gt", 0)), name="ship_tariff_maxdist_pos"),
        ),
    ]
