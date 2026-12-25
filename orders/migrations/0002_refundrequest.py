import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("orders", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="RefundRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("requested_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("reason", models.TextField()),
                ("status", models.CharField(choices=[("pending", "Pending review"), ("approved", "Approved; awaiting provider refund"), ("rejected", "Rejected"), ("refunded", "Provider-confirmed refund recorded")], default="pending", max_length=16)),
                ("review_note", models.TextField(blank=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="refund_requests", to=settings.AUTH_USER_MODEL)),
                ("order_item", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="refund_requests", to="orders.orderitem")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_refund_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(model_name="refundrequest", index=models.Index(fields=["customer", "status"], name="orders_ref_customer_status_idx")),
        migrations.AddIndex(model_name="refundrequest", index=models.Index(fields=["status", "created_at"], name="orders_ref_status_created_idx")),
    ]
