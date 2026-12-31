import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("group_finance", "0006_ledger_posting_maps")]
    operations = [
        migrations.CreateModel(
            name="MarketplaceCommissionPostingMap",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("is_active", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("clearing_asset_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="marketplace_clearing_maps", to="group_finance.ledgeraccount")),
                ("commission_income_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="marketplace_income_maps", to="group_finance.ledgeraccount")),
                ("seller_payable_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="marketplace_seller_payable_maps", to="group_finance.ledgeraccount")),
            ],
        ),
    ]
