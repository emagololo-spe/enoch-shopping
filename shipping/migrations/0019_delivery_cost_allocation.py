# Immutable Finance allocation bridge between seller delivery fees and courier costs.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0018_order_delivery_leg"),
        ("shipping", "0024_courier_earning_ledger"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryCostAllocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("currency", models.CharField(max_length=3)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("status", models.CharField(choices=[("pending", "Awaiting Finance approval"), ("approved", "Approved"), ("rejected", "Rejected")], db_index=True, default="pending", max_length=12)),
                ("review_note", models.CharField(blank=True, max_length=500)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("courier_earning", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_cost_allocations", to="shipping.courierearning")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_cost_allocations_created", to=settings.AUTH_USER_MODEL)),
                ("delivery_leg", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cost_allocations", to="shipping.orderdeliveryleg")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="delivery_cost_allocations_reviewed", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.AddConstraint(
            model_name="deliverycostallocation",
            constraint=models.UniqueConstraint(fields=("delivery_leg", "courier_earning"), name="ship_delivery_courier_pair_once"),
        ),
        migrations.AddConstraint(
            model_name="deliverycostallocation",
            constraint=models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="ship_delivery_cost_alloc_positive"),
        ),
        migrations.AddConstraint(
            model_name="deliverycostallocation",
            constraint=models.CheckConstraint(
                condition=(models.Q(("status", "pending"), ("reviewed_by__isnull", True), ("reviewed_at__isnull", True))
                           | models.Q(("status__in", ["approved", "rejected"]), ("reviewed_by__isnull", False), ("reviewed_at__isnull", False))),
                name="ship_delivery_cost_alloc_review_state",
            ),
        ),
        migrations.CreateModel(
            name="DeliveryCostAllocationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=24)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="delivery_cost_allocation_events", to=settings.AUTH_USER_MODEL)),
                ("allocation", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.deliverycostallocation")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
