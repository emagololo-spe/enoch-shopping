import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0009_seller_payout_verification_snapshot"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerVerificationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("previous_status", models.CharField(blank=True, max_length=12)),
                ("new_status", models.CharField(choices=[("pending", "Pending verification"), ("verified", "Verified"), ("suspended", "Suspended")], max_length=12)),
                ("reason", models.CharField(max_length=1000)),
                ("identity_checked", models.BooleanField(default=False)),
                ("business_checked", models.BooleanField(default=False)),
                ("contact_checked", models.BooleanField(default=False)),
                ("location_checked", models.BooleanField(default=False)),
                ("evidence_reference", models.CharField(blank=True, max_length=180)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_verification_events", to=settings.AUTH_USER_MODEL)),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="verification_events", to="sellers.sellerprofile")),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.CreateModel(
            name="SellerAppeal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reason", models.CharField(max_length=1500)),
                ("evidence_reference", models.CharField(blank=True, max_length=180)),
                ("status", models.CharField(choices=[("submitted", "Submitted"), ("in_review", "In review"), ("upheld", "Decision upheld"), ("reinstated", "Seller reinstated"), ("closed", "Closed")], default="submitted", max_length=12)),
                ("decision_note", models.CharField(blank=True, max_length=1500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("reviewer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_seller_appeals", to=settings.AUTH_USER_MODEL)),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="appeals", to="sellers.sellerprofile")),
                ("submitted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="submitted_seller_appeals", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddConstraint(
            model_name="sellerappeal",
            constraint=models.UniqueConstraint(condition=models.Q(("status__in", ["submitted", "in_review"])), fields=("seller",), name="one_open_seller_appeal"),
        ),
        migrations.CreateModel(
            name="SellerAppealEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("previous_status", models.CharField(blank=True, max_length=12)),
                ("new_status", models.CharField(choices=[("submitted", "Submitted"), ("in_review", "In review"), ("upheld", "Decision upheld"), ("reinstated", "Seller reinstated"), ("closed", "Closed")], max_length=12)),
                ("note", models.CharField(blank=True, max_length=1500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_appeal_events", to=settings.AUTH_USER_MODEL)),
                ("appeal", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="sellers.sellerappeal")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
