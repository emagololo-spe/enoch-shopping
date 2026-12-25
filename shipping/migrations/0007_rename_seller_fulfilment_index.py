from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0006_seller_item_fulfilment"),
    ]

    operations = [
        migrations.RenameIndex(
            model_name="selleritemfulfilment",
            old_name="shipping_seller_item_status_idx",
            new_name="sh_seller_item_status_idx",
        ),
    ]
