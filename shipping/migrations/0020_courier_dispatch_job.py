# Generated for independent courier dispatch acceptance.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0019_delivery_partner_application"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CourierDispatchJob",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("open", "Open for acceptance"), ("accepted", "Accepted by courier"), ("cancelled", "Cancelled")], db_index=True, default="open", max_length=16)),
                ("opened_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("accepted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="accepted_jobs", to="shipping.deliverypartnerapplication")),
                ("opened_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="courier_jobs_opened", to=settings.AUTH_USER_MODEL)),
                ("shipment", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="courier_dispatch_job", to="shipping.shipment")),
            ],
            options={"ordering": ["opened_at", "pk"]},
        ),
        migrations.AddConstraint(
            model_name="courierdispatchjob",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("status", "open"), ("accepted_by__isnull", True), ("accepted_at__isnull", True))
                    | models.Q(("status", "accepted"), ("accepted_by__isnull", False), ("accepted_at__isnull", False))
                    | models.Q(("status", "cancelled"))
                ),
                name="ship_courier_job_state_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="courierdispatchjob",
            constraint=models.UniqueConstraint(
                fields=("accepted_by",),
                condition=models.Q(("status", "accepted")),
                name="ship_courier_one_active_job",
            ),
        ),
        migrations.CreateModel(
            name="CourierDispatchEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("opened", "Opened"), ("accepted", "Accepted"), ("cancelled", "Cancelled")], max_length=20)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="courier_dispatch_events", to=settings.AUTH_USER_MODEL)),
                ("job", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.courierdispatchjob")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
