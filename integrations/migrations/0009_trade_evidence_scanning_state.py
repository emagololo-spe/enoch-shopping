from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0008_trade_evidence_scan_events"),
    ]

    operations = [
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="scan_started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="tradeevidencerecord",
            name="scan_status",
            field=models.CharField(
                choices=[
                    ("not_scanned", "Not scanned"),
                    ("queued", "Queued for malware scan"),
                    ("scanning", "Malware scan in progress"),
                    ("clean", "Scanner reported clean"),
                    ("infected", "Malware detected"),
                    ("error", "Scanner error"),
                ],
                default="not_scanned",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="tradeevidencescanevent",
            name="outcome",
            field=models.CharField(choices=[("not_scanned", "Not scanned"), ("queued", "Queued for malware scan"), ("scanning", "Malware scan in progress"), ("clean", "Scanner reported clean"), ("infected", "Malware detected"), ("error", "Scanner error")], max_length=16),
        ),
    ]
