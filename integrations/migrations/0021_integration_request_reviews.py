from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0020_integration_request_workflow"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="IntegrationRequestReview",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("review_type", models.CharField(choices=[("security", "Security review"), ("finance_compliance", "Finance and compliance review")], max_length=24)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("approved", "Approved"), ("changes_requested", "Changes requested"), ("rejected", "Rejected")], default="pending", max_length=24)),
                ("note", models.CharField(blank=True, max_length=1500)),
                ("assigned_at", models.DateTimeField(auto_now_add=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assigned_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_integration_review_assignments", to=settings.AUTH_USER_MODEL)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="reviews", to="integrations.integrationrequest")),
                ("reviewer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_integration_reviews", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("review_type", "pk")},
        ),
        migrations.AddConstraint(
            model_name="integrationrequestreview",
            constraint=models.UniqueConstraint(fields=("request", "review_type"), name="etg_req_review_type_uniq"),
        ),
        migrations.AddIndex(
            model_name="integrationrequestreview",
            index=models.Index(fields=["reviewer", "status"], name="etg_req_reviewer_status_idx"),
        ),
    ]
