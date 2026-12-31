import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0010_seller_verification_and_appeals"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerCaseReview",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("assigned", "Assigned"), ("submitted", "Findings submitted")], default="assigned", max_length=12)),
                ("findings", models.CharField(blank=True, max_length=3000)),
                ("recommendation", models.CharField(blank=True, choices=[("verify", "Recommend verification"), ("maintain", "Recommend maintaining current status"), ("suspend", "Recommend suspension"), ("reassess", "Recommend further assessment")], max_length=20)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assigned_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_case_reviews_assigned", to=settings.AUTH_USER_MODEL)),
                ("reviewer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assigned_seller_case_reviews", to=settings.AUTH_USER_MODEL)),
                ("seller", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="case_review", to="sellers.sellerprofile")),
            ],
        ),
        migrations.CreateModel(
            name="SellerCaseReviewEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("assigned", "Assigned"), ("reassigned", "Reassigned"), ("submitted", "Findings submitted")], max_length=12)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_case_review_events", to=settings.AUTH_USER_MODEL)),
                ("reviewer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_case_review_event_targets", to=settings.AUTH_USER_MODEL)),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="case_review_events", to="sellers.sellerprofile")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
