from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0010_trade_evidence_access_events"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="retention_until",
            field=models.DateField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="legal_hold",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="legal_hold_reason",
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="legal_hold_set_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="trade_evidence_legal_holds", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="legal_hold_set_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="storage_deletion_status",
            field=models.CharField(choices=[("active", "Active"), ("deleted", "Deleted"), ("failed", "Deletion failed")], default="active", max_length=16),
        ),
        migrations.AddField(
            model_name="tradeevidencerecord",
            name="storage_deleted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="TradeEvidenceDeletionEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("requested", "Deletion authorised and requested"), ("deleted", "Private object deleted"), ("failed", "Deletion failed")], max_length=16)),
                ("object_key", models.CharField(max_length=500)),
                ("sha256_checksum", models.CharField(blank=True, max_length=64)),
                ("reason", models.CharField(max_length=500)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="approved_trade_evidence_deletions", to=settings.AUTH_USER_MODEL)),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="deletion_events", to="integrations.tradeevidencerecord")),
            ],
            options={"ordering": ("-occurred_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="tradeevidencedeletionevent",
            index=models.Index(fields=["evidence", "occurred_at"], name="trade_evidence_delete_idx"),
        ),
    ]
