# Manual-address delivery pricing and auditable assessment records.
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0020_courier_dispatch_job"),
        ("sellers", "0007_seller_store_gps_location"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="deliverytariff",
            name="manual_address_fee",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=14, null=True,
                help_text="Owner-set flat fee for manual-address assessment; leave blank to disable.",
            ),
        ),
        migrations.CreateModel(
            name="ManualDeliveryAssessment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("address_snapshot", models.CharField(max_length=500)),
                ("status", models.CharField(choices=[("pending", "Pending logistics review"), ("approved", "Approved; awaiting customer acceptance"), ("rejected", "Rejected"), ("cancelled", "Cancelled")], db_index=True, default="pending", max_length=16)),
                ("currency_snapshot", models.CharField(blank=True, max_length=3)),
                ("fee_snapshot", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.CharField(blank=True, max_length=1000)),
                ("expires_at", models.DateTimeField(blank=True, null=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="manual_delivery_assessments", to=settings.AUTH_USER_MODEL)),
                ("delivery_location", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="manual_delivery_assessments", to="shipping.customerdeliverylocation")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="manual_delivery_assessments_reviewed", to=settings.AUTH_USER_MODEL)),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="manual_delivery_assessments", to="sellers.sellerprofile")),
                ("tariff", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="manual_delivery_assessments", to="shipping.deliverytariff")),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddIndex(
            model_name="manualdeliveryassessment",
            index=models.Index(fields=["status", "created_at"], name="ship_manual_status_created_idx"),
        ),
        migrations.CreateModel(
            name="ManualDeliveryAssessmentEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("requested", "Requested"), ("approved", "Approved"), ("rejected", "Rejected"), ("accepted", "Accepted"), ("cancelled", "Cancelled")], max_length=20)),
                ("detail", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="manual_delivery_assessment_events", to=settings.AUTH_USER_MODEL)),
                ("assessment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.manualdeliveryassessment")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
