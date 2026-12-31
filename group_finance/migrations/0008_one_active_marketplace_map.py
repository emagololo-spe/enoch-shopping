from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("group_finance", "0007_marketplace_commission_posting_map")]
    operations = [
        migrations.AddConstraint(
            model_name="marketplacecommissionpostingmap",
            constraint=models.UniqueConstraint(
                fields=("is_active",),
                condition=models.Q(is_active=True),
                name="etg_one_active_marketplace_map",
            ),
        ),
    ]
