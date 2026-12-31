from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0006_product_low_stock_threshold"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="InventoryCountSubmission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("system_available_quantity", models.PositiveIntegerField()),
                ("counted_available_quantity", models.PositiveIntegerField()),
                ("variance", models.IntegerField()),
                ("reason", models.CharField(max_length=500)),
                ("idempotency_key", models.UUIDField(default=uuid.uuid4, unique=True)),
                ("status", models.CharField(choices=[("pending", "Pending review"), ("approved", "Approved"), ("rejected", "Rejected"), ("stale", "Stale — recount required")], default="pending", max_length=12)),
                ("review_note", models.CharField(blank=True, max_length=500)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="inventory_count_submissions", to=settings.AUTH_USER_MODEL)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="inventory_count_submissions", to="catalog.product")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_inventory_counts", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("created_at", "pk")},
        ),
        migrations.AddConstraint(
            model_name="inventorycountsubmission",
            constraint=models.CheckConstraint(condition=models.Q(variance=models.F("counted_available_quantity") - models.F("system_available_quantity")), name="catalog_count_variance_matches"),
        ),
        migrations.AddConstraint(
            model_name="inventorycountsubmission",
            constraint=models.UniqueConstraint(condition=models.Q(status="pending"), fields=("product",), name="catalog_one_pending_stock_count"),
        ),
        migrations.AddIndex(
            model_name="inventorycountsubmission",
            index=models.Index(fields=["status", "created_at"], name="cat_count_status_created_idx"),
        ),
    ]
