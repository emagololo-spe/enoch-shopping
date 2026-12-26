from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0007_trade_evidence_scan_state"),
    ]

    operations = [
        migrations.CreateModel(
            name="TradeEvidenceScanEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("scanner_name", models.CharField(max_length=80)),
                ("scan_reference", models.CharField(max_length=160)),
                ("outcome", models.CharField(choices=[("not_scanned", "Not scanned"), ("queued", "Queued for malware scan"), ("clean", "Scanner reported clean"), ("infected", "Malware detected"), ("error", "Scanner error")], max_length=16)),
                ("completed_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="scan_events", to="integrations.tradeevidencerecord")),
            ],
            options={"ordering": ("-completed_at", "-pk")},
        ),
    ]
