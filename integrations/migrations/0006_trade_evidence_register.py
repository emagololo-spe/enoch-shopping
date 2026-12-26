from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0005_trade_party_and_compliance"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TradeEvidenceRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("document_type", models.CharField(choices=[("business_registration", "Business registration"), ("tax", "Tax or revenue document"), ("certificate_of_origin", "Certificate of origin"), ("commercial_invoice", "Commercial invoice"), ("packing_list", "Packing list"), ("quality_certificate", "Quality or inspection certificate"), ("export_permit", "Export permit"), ("import_permit", "Import permit"), ("contract", "Contract or purchase order"), ("other", "Other supporting evidence")], max_length=32)),
                ("title", models.CharField(max_length=180)),
                ("issuing_country", models.CharField(blank=True, max_length=80)),
                ("reference_number", models.CharField(blank=True, max_length=120)),
                ("storage_backend", models.CharField(blank=True, help_text="Configured private object-storage alias; never a public URL.", max_length=40)),
                ("private_object_key", models.CharField(blank=True, help_text="Private object key only; never a public URL or filesystem path.", max_length=500)),
                ("sha256_checksum", models.CharField(blank=True, max_length=64)),
                ("content_type", models.CharField(blank=True, max_length=120)),
                ("file_size_bytes", models.PositiveBigIntegerField(blank=True, null=True)),
                ("review_status", models.CharField(choices=[("pending", "Pending review"), ("accepted", "Accepted for internal file"), ("rejected", "Rejected or unreadable"), ("replacement", "Replacement requested")], default="pending", max_length=16)),
                ("private_review_note", models.TextField(blank=True, max_length=2000)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("compliance_review", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="evidence_records", to="integrations.tradecompliancereview")),
                ("recorded_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="recorded_trade_evidence", to=settings.AUTH_USER_MODEL)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_trade_evidence", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.AddIndex(
            model_name="tradeevidencerecord",
            index=models.Index(fields=["compliance_review", "review_status"], name="trade_evidence_status_idx"),
        ),
    ]
