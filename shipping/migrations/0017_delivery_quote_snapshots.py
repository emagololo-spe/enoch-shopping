# Preserve the exact route coordinates and tariff values used for each quote.
from django.db import migrations, models


def populate_quote_snapshots(apps, schema_editor):
    DeliveryQuote = apps.get_model("shipping", "DeliveryQuote")
    database = schema_editor.connection.alias
    for quote in DeliveryQuote.objects.using(database).select_related(
        "seller", "delivery_location", "tariff"
    ).iterator():
        seller = quote.seller
        location = quote.delivery_location
        tariff = quote.tariff
        coordinates = (
            seller.store_latitude, seller.store_longitude,
            location.latitude, location.longitude,
        )
        if any(value is None for value in coordinates):
            raise RuntimeError(
                "Cannot migrate a delivery quote without both original GPS pins. "
                "Review affected quote records before retrying this migration."
            )
        quote.origin_latitude = seller.store_latitude
        quote.origin_longitude = seller.store_longitude
        quote.destination_latitude = location.latitude
        quote.destination_longitude = location.longitude
        quote.base_fee_snapshot = tariff.base_fee
        quote.rate_per_km_snapshot = tariff.rate_per_km
        quote.minimum_fee_snapshot = tariff.minimum_fee
        quote.save(update_fields=[
            "origin_latitude", "origin_longitude",
            "destination_latitude", "destination_longitude",
            "base_fee_snapshot", "rate_per_km_snapshot", "minimum_fee_snapshot",
        ])


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0016_delivery_quote"),
    ]

    operations = [
        migrations.AddField(
            model_name="deliveryquote",
            name="origin_latitude",
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name="deliveryquote",
            name="origin_longitude",
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name="deliveryquote",
            name="destination_latitude",
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name="deliveryquote",
            name="destination_longitude",
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name="deliveryquote",
            name="base_fee_snapshot",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True),
        ),
        migrations.AddField(
            model_name="deliveryquote",
            name="rate_per_km_snapshot",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True),
        ),
        migrations.AddField(
            model_name="deliveryquote",
            name="minimum_fee_snapshot",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True),
        ),
        migrations.RunPython(populate_quote_snapshots, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="deliveryquote",
            name="origin_latitude",
            field=models.DecimalField(decimal_places=6, max_digits=9),
        ),
        migrations.AlterField(
            model_name="deliveryquote",
            name="origin_longitude",
            field=models.DecimalField(decimal_places=6, max_digits=9),
        ),
        migrations.AlterField(
            model_name="deliveryquote",
            name="destination_latitude",
            field=models.DecimalField(decimal_places=6, max_digits=9),
        ),
        migrations.AlterField(
            model_name="deliveryquote",
            name="destination_longitude",
            field=models.DecimalField(decimal_places=6, max_digits=9),
        ),
        migrations.AlterField(
            model_name="deliveryquote",
            name="base_fee_snapshot",
            field=models.DecimalField(decimal_places=2, max_digits=14),
        ),
        migrations.AlterField(
            model_name="deliveryquote",
            name="rate_per_km_snapshot",
            field=models.DecimalField(decimal_places=2, max_digits=14),
        ),
        migrations.AlterField(
            model_name="deliveryquote",
            name="minimum_fee_snapshot",
            field=models.DecimalField(decimal_places=2, max_digits=14),
        ),
    ]
