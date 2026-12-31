from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("commissions", "0004_refundadjustment")]

    operations = [
        migrations.AlterField(
            model_name="refundadjustment",
            name="provider_reference",
            field=models.CharField(max_length=180, unique=True),
        ),
    ]
