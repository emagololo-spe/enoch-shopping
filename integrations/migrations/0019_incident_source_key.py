# Add an idempotency key for automated operational alerts.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0018_etg_operational_incidents"),
    ]

    operations = [
        migrations.AddField(
            model_name="etgoperationalincident",
            name="source_key",
            field=models.CharField(blank=True, max_length=64, null=True, unique=True),
        ),
    ]
