# Generated for ETG fleet and dispatch management.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0011_shipment_verification"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryPartner",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=160)),
                ("code", models.SlugField(max_length=80, unique=True)),
                ("contact_name", models.CharField(blank=True, max_length=120)),
                ("phone", models.CharField(blank=True, max_length=40)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="FleetDriver",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=160)),
                ("phone", models.CharField(max_length=40)),
                ("licence_number", models.CharField(max_length=80, unique=True)),
                ("active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("partner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="drivers", to="shipping.deliverypartner")),
            ],
            options={"ordering": ["full_name"]},
        ),
        migrations.CreateModel(
            name="FleetVehicle",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("registration_number", models.CharField(max_length=40, unique=True)),
                ("vehicle_type", models.CharField(max_length=80)),
                ("capacity_kg", models.DecimalField(blank=True, decimal_places=2, max_digits=9, null=True)),
                ("active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("partner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="vehicles", to="shipping.deliverypartner")),
            ],
            options={"ordering": ["registration_number"]},
        ),
        migrations.CreateModel(
            name="ShipmentAssignment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("assigned_at", models.DateTimeField(default=timezone.now)),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("active", models.BooleanField(default=True)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("assigned_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shipment_assignments_made", to=settings.AUTH_USER_MODEL)),
                ("driver", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="shipping.fleetdriver")),
                ("partner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="shipping.deliverypartner")),
                ("shipment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="shipping.shipment")),
                ("vehicle", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="shipping.fleetvehicle")),
            ],
            options={"ordering": ["-assigned_at", "-pk"]},
        ),
        migrations.AddConstraint(
            model_name="shipmentassignment",
            constraint=models.UniqueConstraint(condition=models.Q(("active", True)), fields=("shipment",), name="ship_one_active_assignment"),
        ),
        migrations.AddConstraint(
            model_name="shipmentassignment",
            constraint=models.UniqueConstraint(condition=models.Q(("active", True)), fields=("driver",), name="ship_driver_one_active_job"),
        ),
        migrations.AddConstraint(
            model_name="shipmentassignment",
            constraint=models.UniqueConstraint(condition=models.Q(("active", True)), fields=("vehicle",), name="ship_vehicle_one_active_job"),
        ),
        migrations.CreateModel(
            name="ShipmentAssignmentEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("assigned", "Assigned"), ("reassigned", "Reassigned"), ("released", "Released")], max_length=24)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shipment_assignment_events", to=settings.AUTH_USER_MODEL)),
                ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.shipmentassignment")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
