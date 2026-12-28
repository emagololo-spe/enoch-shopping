# Provider-neutral disbursement instruction, attempt and audit records.
import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0013_courier_payable_posting_map"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DisbursementInstruction",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_kind", models.CharField(choices=[("seller_payout", "Seller payout"), ("courier_earning", "Courier earning"), ("payroll_line", "Payroll line")], max_length=24)),
                ("source_id", models.PositiveBigIntegerField()),
                ("source_reference", models.CharField(max_length=100)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0.01"))])),
                ("currency", models.CharField(max_length=3)),
                ("provider", models.CharField(max_length=32)),
                ("recipient_reference", models.CharField(max_length=180)),
                ("recipient_masked", models.CharField(max_length=80)),
                ("recipient_verified_at", models.DateTimeField()),
                ("idempotency_key", models.CharField(max_length=100, unique=True)),
                ("status", models.CharField(choices=[("awaiting_approval", "Awaiting independent approval"), ("approved", "Approved; not yet submitted"), ("submitted", "Submitted to provider"), ("unknown", "Provider outcome unknown; retries frozen"), ("succeeded", "Provider-confirmed success"), ("failed", "Provider-confirmed failure"), ("cancelled", "Cancelled before submission")], db_index=True, default="awaiting_approval", max_length=20)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("provider_transaction_reference", models.CharField(blank=True, max_length=180)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("failure_code", models.CharField(blank=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_disbursement_instructions", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_disbursement_instructions", to=settings.AUTH_USER_MODEL)),
                ("submitted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="submitted_disbursement_instructions", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddConstraint(model_name="disbursementinstruction", constraint=models.UniqueConstraint(fields=("source_kind", "source_id"), name="etg_disb_source_once")),
        migrations.AddConstraint(model_name="disbursementinstruction", constraint=models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="etg_disb_amount_positive")),
        migrations.AddConstraint(model_name="disbursementinstruction", constraint=models.CheckConstraint(condition=models.Q(("currency__regex", "^[A-Z]{3}$")), name="etg_disb_currency_iso")),
        migrations.AddConstraint(model_name="disbursementinstruction", constraint=models.CheckConstraint(condition=(models.Q(("status", "awaiting_approval"), ("approved_by__isnull", True), ("approved_at__isnull", True)) | models.Q(("status__in", ["approved", "submitted", "unknown", "succeeded", "failed", "cancelled"]), ("approved_by__isnull", False), ("approved_at__isnull", False))), name="etg_disb_approval_state")),
        migrations.AddConstraint(model_name="disbursementinstruction", constraint=models.CheckConstraint(condition=(models.Q(("status__in", ["awaiting_approval", "approved", "cancelled"]), ("submitted_by__isnull", True), ("submitted_at__isnull", True)) | models.Q(("status__in", ["submitted", "unknown", "succeeded", "failed"]), ("submitted_by__isnull", False), ("submitted_at__isnull", False))), name="etg_disb_submission_state")),
        migrations.AddConstraint(model_name="disbursementinstruction", constraint=models.CheckConstraint(condition=(models.Q(("status", "succeeded"), ("provider_transaction_reference__gt", ""), ("confirmed_at__isnull", False)) | (models.Q(("status", "succeeded"), _negated=True) & models.Q(("confirmed_at__isnull", True)))), name="etg_disb_success_evidence")),
        migrations.AddIndex(model_name="disbursementinstruction", index=models.Index(fields=["status", "provider", "created_at"], name="etg_disb_status_provider_idx")),
        migrations.CreateModel(
            name="DisbursementAttempt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("attempt_number", models.PositiveSmallIntegerField()),
                ("request_reference", models.CharField(max_length=100, unique=True)),
                ("request_fingerprint", models.CharField(max_length=64)),
                ("outcome", models.CharField(choices=[("submitted", "Submitted; awaiting provider result"), ("unknown", "Unknown outcome; no retry permitted"), ("succeeded", "Provider-confirmed success"), ("failed", "Provider-confirmed failure")], default="submitted", max_length=12)),
                ("provider_transaction_reference", models.CharField(blank=True, max_length=180, null=True, unique=True)),
                ("safe_provider_status", models.CharField(blank=True, max_length=64)),
                ("started_at", models.DateTimeField(auto_now_add=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("instruction", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="attempts", to="group_finance.disbursementinstruction")),
                ("started_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="disbursement_attempts_started", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["attempt_number"]},
        ),
        migrations.AddConstraint(model_name="disbursementattempt", constraint=models.UniqueConstraint(fields=("instruction", "attempt_number"), name="etg_disb_attempt_number_once")),
        migrations.AddConstraint(model_name="disbursementattempt", constraint=models.CheckConstraint(condition=models.Q(("attempt_number__gt", 0)), name="etg_disb_attempt_positive")),
        migrations.CreateModel(
            name="DisbursementEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=32)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("safe_metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="disbursement_events", to=settings.AUTH_USER_MODEL)),
                ("instruction", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="group_finance.disbursementinstruction")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
