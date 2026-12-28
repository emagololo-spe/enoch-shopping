from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0019_courier_payout_destination"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CourierEarningRate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("transport_mode", models.CharField(choices=[("motorcycle", "Motorcycle"), ("bicycle", "Bicycle"), ("car", "Car"), ("van", "Van"), ("walking", "Walking")], max_length=16)),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("amount_per_delivery", models.DecimalField(decimal_places=2, max_digits=14)),
                ("effective_from", models.DateField(default=django.utils.timezone.localdate)),
                ("effective_until", models.DateField(blank=True, null=True)),
                ("is_active", models.BooleanField(default=False)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_courier_earning_rates", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_courier_earning_rates", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["transport_mode", "currency", "-effective_from"]},
        ),
        migrations.CreateModel(
            name="CourierEarning",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_type", models.CharField(choices=[("fleet", "ETG fleet assignment"), ("independent", "Independent courier job")], max_length=16)),
                ("transport_mode", models.CharField(choices=[("motorcycle", "Motorcycle"), ("bicycle", "Bicycle"), ("car", "Car"), ("van", "Van"), ("walking", "Walking")], max_length=16)),
                ("currency", models.CharField(blank=True, max_length=3)),
                ("amount", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("payment_reference", models.CharField(blank=True, max_length=160)),
                ("payment_amount", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("status", models.CharField(choices=[("on_hold", "On hold — reconciliation required"), ("pending_review", "Awaiting Finance review"), ("approved", "Approved for payout"), ("paid", "Paid"), ("cancelled", "Cancelled")], db_index=True, default="on_hold", max_length=20)),
                ("hold_reason", models.CharField(blank=True, max_length=240)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("delivery_proof", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="courier_earning", to="shipping.deliveryproof")),
                ("dispatch_job", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="courier_earnings", to="shipping.courierdispatchjob")),
                ("fleet_assignment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="courier_earnings", to="shipping.shipmentassignment")),
                ("courier_user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="enock_courier_earnings", to=settings.AUTH_USER_MODEL)),
                ("rate", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="earnings", to="shipping.courierearningrate")),
                ("shipment", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="courier_earning", to="shipping.shipment")),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.CreateModel(
            name="CourierEarningEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=32)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="courier_earning_events", to=settings.AUTH_USER_MODEL)),
                ("earning", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.courierearning")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.AddConstraint(model_name="courierearningrate", constraint=models.CheckConstraint(condition=models.Q(("amount_per_delivery__gt", 0)), name="ship_courier_rate_positive")),
        migrations.AddConstraint(model_name="courierearningrate", constraint=models.UniqueConstraint(fields=("transport_mode", "currency", "effective_from"), name="ship_courier_rate_effective_unique")),
        migrations.AddIndex(model_name="courierearning", index=models.Index(fields=["courier_user", "status", "created_at"], name="ship_courier_earn_user_idx")),
        migrations.AddIndex(model_name="courierearning", index=models.Index(fields=["status", "currency"], name="ship_courier_earn_status_idx")),
        migrations.AddConstraint(model_name="courierearning", constraint=models.CheckConstraint(condition=(models.Q(("source_type", "fleet"), ("fleet_assignment__isnull", False), ("dispatch_job__isnull", True)) | models.Q(("source_type", "independent"), ("fleet_assignment__isnull", True), ("dispatch_job__isnull", False))), name="ship_courier_earning_one_source")),
        migrations.AddConstraint(model_name="courierearning", constraint=models.CheckConstraint(condition=(models.Q(("status", "on_hold")) | models.Q(("rate__isnull", False), ("amount__gt", 0), ("currency__gt", ""), ("payment_reference__gt", ""))), name="ship_courier_earning_ready_complete")),
    ]
