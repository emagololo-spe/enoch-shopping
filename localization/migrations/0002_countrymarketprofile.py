import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("localization", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CountryMarketProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("stage", models.CharField(choices=[("planned", "Planned"), ("pilot", "Pilot"), ("live", "Live"), ("suspended", "Suspended")], default="planned", max_length=12)),
                ("supported_languages", models.JSONField(blank=True, default=list)),
                ("supported_currencies", models.JSONField(blank=True, default=list)),
                ("payment_methods", models.JSONField(blank=True, default=list)),
                ("shipping_methods", models.JSONField(blank=True, default=list)),
                ("legal_status", models.CharField(choices=[("not_started", "Not started"), ("in_review", "In review"), ("verified", "Verified"), ("not_applicable", "Not applicable")], default="not_started", max_length=16)),
                ("privacy_status", models.CharField(choices=[("not_started", "Not started"), ("in_review", "In review"), ("verified", "Verified"), ("not_applicable", "Not applicable")], default="not_started", max_length=16)),
                ("tax_status", models.CharField(choices=[("not_started", "Not started"), ("in_review", "In review"), ("verified", "Verified"), ("not_applicable", "Not applicable")], default="not_started", max_length=16)),
                ("payments_status", models.CharField(choices=[("not_started", "Not started"), ("in_review", "In review"), ("verified", "Verified"), ("not_applicable", "Not applicable")], default="not_started", max_length=16)),
                ("logistics_status", models.CharField(choices=[("not_started", "Not started"), ("in_review", "In review"), ("verified", "Verified"), ("not_applicable", "Not applicable")], default="not_started", max_length=16)),
                ("support_status", models.CharField(choices=[("not_started", "Not started"), ("in_review", "In review"), ("verified", "Verified"), ("not_applicable", "Not applicable")], default="not_started", max_length=16)),
                ("terms_url", models.URLField(blank=True)),
                ("privacy_notice_url", models.URLField(blank=True)),
                ("support_email", models.EmailField(blank=True, max_length=254)),
                ("support_phone", models.CharField(blank=True, max_length=40)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("internal_notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("country", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="market_profile", to="localization.country")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_etg_markets", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["country__name"],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("stage__in", ["planned", "pilot", "live", "suspended"])), name="etg_market_valid_stage"),
                ],
            },
        ),
    ]
