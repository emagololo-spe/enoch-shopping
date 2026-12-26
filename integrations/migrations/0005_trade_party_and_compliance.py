from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0004_trade_opportunities"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TradePartyProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("contact_name", models.CharField(max_length=120)),
                ("contact_email", models.EmailField(max_length=254)),
                ("organisation_name", models.CharField(max_length=160)),
                ("country", models.CharField(max_length=80)),
                ("party_type", models.CharField(choices=[("supplier", "Supplier"), ("buyer", "Buyer"), ("both", "Supplier and buyer")], max_length=12)),
                ("sector", models.CharField(max_length=120)),
                ("website_url", models.URLField(blank=True)),
                ("public_description", models.CharField(max_length=360)),
                ("verification_status", models.CharField(choices=[("pending", "Pending review"), ("reviewing", "Under review"), ("verified", "Verified by ETG review"), ("rejected", "Not approved"), ("suspended", "Suspended")], default="pending", max_length=16)),
                ("is_public", models.BooleanField(default=False)),
                ("private_review_note", models.TextField(blank=True, max_length=2000)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_trade_parties", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("organisation_name",)},
        ),
        migrations.AddIndex(
            model_name="tradepartyprofile",
            index=models.Index(fields=["verification_status", "is_public"], name="trade_party_public_idx"),
        ),
        migrations.CreateModel(
            name="TradeComplianceReview",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("not_started", "Not started"), ("reviewing", "Under review"), ("action_required", "Further checks required"), ("cleared", "Internal review cleared"), ("rejected", "Not cleared")], default="not_started", max_length=16)),
                ("origin_country_checks", models.CharField(blank=True, max_length=500)),
                ("destination_country_checks", models.CharField(blank=True, max_length=500)),
                ("document_checklist", models.TextField(blank=True, max_length=2000)),
                ("internal_notes", models.TextField(blank=True, max_length=3000)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("opportunity", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="compliance_reviews", to="integrations.tradeopportunity")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="trade_compliance_reviews", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-updated_at",)},
        ),
    ]
