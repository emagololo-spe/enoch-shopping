# Generated for ETG refund dispute workflow.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0008_refund_amount_positive"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RefundDispute",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reason", models.TextField()),
                ("status", models.CharField(choices=[("submitted", "Submitted"), ("customer_upheld", "Customer decision upheld"), ("finance_upheld", "Finance decision upheld")], default="submitted", max_length=20)),
                ("resolution_note", models.TextField(blank=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="refund_disputes", to=settings.AUTH_USER_MODEL)),
                ("refund_request", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="dispute", to="orders.refundrequest")),
                ("resolved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="resolved_refund_disputes", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["status", "created_at"], name="orders_disp_status_date_idx"),
                    models.Index(fields=["customer", "created_at"], name="orders_disp_customer_date_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="RefundDisputeEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_status", models.CharField(blank=True, max_length=20)),
                ("to_status", models.CharField(choices=[("submitted", "Submitted"), ("customer_upheld", "Customer decision upheld"), ("finance_upheld", "Finance decision upheld")], max_length=20)),
                ("action", models.CharField(max_length=48)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="refund_dispute_events", to=settings.AUTH_USER_MODEL)),
                ("dispute", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="orders.refunddispute")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
