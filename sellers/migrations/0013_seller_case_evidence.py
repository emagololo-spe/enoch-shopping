from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0014_seller_evidence_media_type"),
        ("sellers", "0012_seller_case_review_snapshots"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerCaseEvidence",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("evidence_type", models.CharField(choices=[("identity", "Identity evidence"), ("business", "Business evidence"), ("contact", "Contact evidence"), ("location", "Location evidence"), ("other", "Other supporting evidence")], max_length=16)),
                ("description", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("appeal", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="evidence_files", to="sellers.sellerappeal")),
                ("asset", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="seller_case_evidence", to="integrations.generalmediaasset")),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="case_evidence", to="sellers.sellerprofile")),
                ("uploaded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="uploaded_seller_case_evidence", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-created_at", "-pk"),
                "indexes": [
                    models.Index(fields=["seller", "created_at"], name="seller_evidence_owner_idx"),
                    models.Index(fields=["appeal", "created_at"], name="seller_evidence_appeal_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="SellerCaseEvidenceEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(default="uploaded", max_length=16)),
                ("note", models.CharField(blank=True, max_length=300)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_case_evidence_events", to=settings.AUTH_USER_MODEL)),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="sellers.sellercaseevidence")),
            ],
            options={"ordering": ("-created_at", "-pk")},
        ),
        migrations.CreateModel(
            name="SellerCaseEvidenceAccessEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_case_evidence_access_events", to=settings.AUTH_USER_MODEL)),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="access_events", to="sellers.sellercaseevidence")),
            ],
            options={
                "ordering": ("-created_at", "-pk"),
                "indexes": [models.Index(fields=["evidence", "created_at"], name="seller_evidence_access_idx")],
            },
        ),
    ]
