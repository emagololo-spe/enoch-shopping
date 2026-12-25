import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0005_general_ledger"),
    ]

    operations = [
        migrations.CreateModel(
            name="LedgerPostingMap",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_type", models.CharField(choices=[("verified_income", "Verified income"), ("paid_expense", "Paid expense")], max_length=24, unique=True)),
                ("is_active", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("credit_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="credit_posting_maps", to="group_finance.ledgeraccount")),
                ("debit_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="debit_posting_maps", to="group_finance.ledgeraccount")),
            ],
            options={"ordering": ["source_type"]},
        ),
    ]
