import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("localization", "0003_taxrule"),
    ]

    operations = [
        migrations.AddField(
            model_name="currencyrate",
            name="source",
            field=models.CharField(choices=[("manual", "Manual entry"), ("central_bank", "Central bank"), ("provider", "Exchange-rate provider"), ("partner", "Financial partner"), ("imported", "Imported feed")], default="manual", max_length=20),
        ),
        migrations.AddField(
            model_name="currencyrate",
            name="source_reference",
            field=models.CharField(blank=True, max_length=240),
        ),
        migrations.AddField(
            model_name="currencyrate",
            name="effective_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.AddField(
            model_name="currencyrate",
            name="expires_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="currencyrate",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
        migrations.AddIndex(
            model_name="currencyrate",
            index=models.Index(fields=["base", "quote", "is_active", "effective_at"], name="etg_fx_pair_active_time_idx"),
        ),
    ]
