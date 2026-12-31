# Generated for the general-media quarantine foundation.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0012_trade_evidence_deletion_approval"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="GeneralMediaAsset",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("asset_type", models.CharField(choices=[("ad_banner", "Advertising banner"), ("ad_video", "Advertising video"), ("ad_thumbnail", "Advertising thumbnail"), ("sponsor_logo", "Sponsorship logo"), ("product_image", "Product image"), ("profile_image", "Profile image"), ("other", "Other approved media")], max_length=32)),
                ("storage_backend", models.CharField(max_length=40)),
                ("private_object_key", models.CharField(max_length=500)),
                ("sha256_checksum", models.CharField(max_length=64)),
                ("content_type", models.CharField(max_length=120)),
                ("file_size_bytes", models.PositiveBigIntegerField()),
                ("processing_status", models.CharField(choices=[("quarantined", "Private quarantine"), ("queued", "Waiting for malware scan"), ("scanning", "Malware scan in progress"), ("clean", "Scan clean; awaiting moderation"), ("infected", "Malware detected"), ("error", "Scan failed or unavailable"), ("released", "Released by an authorised workflow"), ("rejected", "Rejected")], default="quarantined", max_length=16)),
                ("moderation_status", models.CharField(choices=[("pending", "Pending moderation"), ("approved", "Approved for release"), ("rejected", "Rejected by moderation")], default="pending", max_length=16)),
                ("scanner_name", models.CharField(blank=True, max_length=80)),
                ("scan_reference", models.CharField(blank=True, max_length=160)),
                ("scanned_at", models.DateTimeField(blank=True, null=True)),
                ("scan_started_at", models.DateTimeField(blank=True, null=True)),
                ("scan_attempts", models.PositiveSmallIntegerField(default=0)),
                ("parent_type", models.CharField(blank=True, max_length=64)),
                ("parent_id", models.PositiveBigIntegerField(blank=True, null=True)),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_etg_media_assets", to=settings.AUTH_USER_MODEL)),
                ("owner", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="etg_media_assets", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-created_at", "-pk"),
                "indexes": [
                    models.Index(fields=["processing_status", "created_at"], name="media_asset_queue_idx"),
                    models.Index(fields=["owner", "created_at"], name="media_asset_owner_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="GeneralMediaScanEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("scanner_name", models.CharField(max_length=80)),
                ("scan_reference", models.CharField(max_length=160)),
                ("outcome", models.CharField(choices=[("clean", "Scanner reported clean"), ("infected", "Malware detected"), ("error", "Scanner error")], max_length=16)),
                ("sha256_checksum", models.CharField(max_length=64)),
                ("file_size_bytes", models.PositiveBigIntegerField()),
                ("completed_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="scan_events", to="integrations.generalmediaasset")),
            ],
            options={"ordering": ("-completed_at", "-pk")},
        ),
    ]
