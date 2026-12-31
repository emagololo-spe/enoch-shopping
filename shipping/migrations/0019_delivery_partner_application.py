# Generated for ETG independent delivery partner applications.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone

class Migration(migrations.Migration):
    dependencies = [("shipping", "0018_order_delivery_leg"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="DeliveryPartnerApplication",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=160)),
                ("phone", models.CharField(max_length=40)),
                ("transport_mode", models.CharField(choices=[("motorcycle", "Motorcycle"), ("bicycle", "Bicycle"), ("car", "Car"), ("van", "Van"), ("walking", "Walking")], max_length=16)),
                ("service_area", models.CharField(max_length=160)),
                ("licence_number", models.CharField(blank=True, max_length=80)),
                ("vehicle_registration", models.CharField(blank=True, max_length=40)),
                ("terms_accepted", models.BooleanField(default=False)),
                ("status", models.CharField(choices=[("pending", "Pending review"), ("approved", "Approved"), ("rejected", "Rejected"), ("suspended", "Suspended")], db_index=True, default="pending", max_length=16)),
                ("submitted_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.CharField(blank=True, max_length=1000)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="delivery_partner_applications_reviewed", to=settings.AUTH_USER_MODEL)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_partner_application", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-submitted_at", "-pk"]},
        ),
        migrations.AddConstraint(model_name="deliverypartnerapplication", constraint=models.CheckConstraint(condition=models.Q(terms_accepted=True), name="ship_partner_terms_accepted")),
    ]
