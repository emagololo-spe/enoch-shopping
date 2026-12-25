# Generated for the ETG payment audit trail.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="PaymentEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("initialized", "Initialized"), ("succeeded", "Succeeded"), ("failed", "Failed"), ("verification_mismatch", "Verification mismatch")], max_length=32)),
                ("previous_status", models.CharField(blank=True, max_length=20)),
                ("current_status", models.CharField(blank=True, max_length=20)),
                ("provider_reference", models.CharField(blank=True, max_length=160)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("safe_metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("payment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="payments.payment")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.AddIndex(
            model_name="paymentevent",
            index=models.Index(fields=["payment", "created_at"], name="payments_pe_payment_4f0a2d_idx"),
        ),
        migrations.AddIndex(
            model_name="paymentevent",
            index=models.Index(fields=["event_type", "created_at"], name="payments_pe_event_t_8a8e1f_idx"),
        ),
    ]
