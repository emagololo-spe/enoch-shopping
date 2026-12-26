from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sellers", "0004_sellerpayout_audit_fields")]

    operations = [
        migrations.AddField(
            model_name="sellerpayout",
            name="refund_reconciliation_reference",
            field=models.CharField(blank=True, max_length=180),
        ),
    ]
