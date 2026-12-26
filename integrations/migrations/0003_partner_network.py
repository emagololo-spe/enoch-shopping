from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0002_seed_payment_cloud_logistics"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PartnerOrganisation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=160, unique=True)),
                ("country", models.CharField(blank=True, max_length=80)),
                ("sector", models.CharField(blank=True, max_length=100)),
                ("website_url", models.URLField(blank=True)),
                ("public_summary", models.CharField(blank=True, max_length=320)),
                ("status", models.CharField(choices=[("prospect", "Prospective"), ("under_review", "Under review"), ("verified", "Verified partner"), ("suspended", "Suspended")], default="prospect", max_length=20)),
                ("is_public", models.BooleanField(default=False)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ("name",)},
        ),
        migrations.CreateModel(
            name="PartnershipEnquiry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("contact_name", models.CharField(max_length=120)),
                ("email", models.EmailField(max_length=254)),
                ("organisation_name", models.CharField(max_length=160)),
                ("country", models.CharField(max_length=80)),
                ("partnership_type", models.CharField(choices=[("technology", "Technology"), ("distribution", "Distribution"), ("supply", "Supply and sourcing"), ("investment", "Investment"), ("logistics", "Logistics"), ("education", "Education and research"), ("other", "Other")], max_length=20)),
                ("message", models.TextField(max_length=2000)),
                ("status", models.CharField(choices=[("new", "New"), ("reviewing", "Reviewing"), ("contacted", "Contacted"), ("accepted", "Accepted"), ("declined", "Declined")], default="new", max_length=16)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_partnership_enquiries", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-created_at",)},
        ),
    ]
