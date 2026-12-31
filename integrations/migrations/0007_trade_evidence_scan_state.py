from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0006_trade_evidence_register"),
    ]

    operations = [
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="scan_status",
            field=models.CharField(
                choices=[
                    ("not_scanned", "Not scanned"),
                    ("queued", "Queued for malware scan"),
                    ("clean", "Scanner reported clean"),
                    ("infected", "Malware detected"),
                    ("error", "Scanner error"),
                ],
                default="not_scanned",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="scanner_name",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="scan_reference",
            field=models.CharField(blank=True, max_length=160),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="scanned_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
