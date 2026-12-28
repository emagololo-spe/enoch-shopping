from django.conf import settings
from django.db import models


class Payment(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="payment")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    provider = models.CharField(max_length=60, default="manual")
    reference = models.CharField(max_length=160, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10)
    customer_phone = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CREATED)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PaymentEvent(models.Model):
    """Append-only, sanitised audit record for a payment lifecycle event."""

    class EventType(models.TextChoices):
        INITIALIZED = "initialized", "Initialized"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        VERIFICATION_MISMATCH = "verification_mismatch", "Verification mismatch"

    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name="events"
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    previous_status = models.CharField(max_length=20, blank=True)
    current_status = models.CharField(max_length=20, blank=True)
    provider_reference = models.CharField(max_length=160, blank=True)
    note = models.CharField(max_length=500, blank=True)
    # Only allowlisted, non-secret diagnostic values belong here. Never store
    # provider payloads, access tokens, card details, OTPs or credentials.
    safe_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        indexes = [
            models.Index(fields=["payment", "created_at"], name="pay_evt_pay_created_idx"),
            models.Index(fields=["event_type", "created_at"], name="pay_evt_type_created_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValueError("Payment events are immutable.")
        if not isinstance(self.safe_metadata, dict):
            raise ValueError("Payment event metadata must be an object.")
        allowed = {"provider_status", "http_status", "verification_result"}
        if set(self.safe_metadata) - allowed:
            raise ValueError("Payment event metadata contains unsupported fields.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Payment events cannot be deleted.")


class CODCashDeclaration(models.Model):
    """Courier's immutable report of cash collected for a delivered COD order.

    A declaration is a claim only. It never creates a successful Payment.
    """
    order = models.OneToOneField(
        "orders.Order", on_delete=models.PROTECT, related_name="cod_cash_declaration"
    )
    shipment = models.OneToOneField(
        "shipping.Shipment", on_delete=models.PROTECT, related_name="cod_cash_declaration"
    )
    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cod_cash_declarations"
    )
    declared_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10)
    expected_order_total = models.DecimalField(max_digits=14, decimal_places=2)
    expected_currency = models.CharField(max_length=10)
    collected_at = models.DateTimeField()
    evidence_reference = models.CharField(max_length=240)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(declared_amount__gt=0), name="cod_decl_amount_positive"),
            models.CheckConstraint(condition=models.Q(expected_order_total__gt=0), name="cod_decl_expected_positive"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD cash declarations are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("COD cash declarations cannot be deleted.")


class CODDeposit(models.Model):
    """Immutable Finance record of a central-account deposit claim.

    The destination_code must identify a pre-approved ETG account alias, never
    an account number, PIN, OTP or credential.
    """
    provider = models.CharField(max_length=40)
    provider_reference = models.CharField(max_length=160, unique=True)
    destination_code = models.CharField(max_length=64)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10)
    deposited_at = models.DateTimeField()
    statement_evidence_reference = models.CharField(max_length=240)
    class Status(models.TextChoices):
        RECORDED = "recorded", "Recorded and available"
        REVERSED = "reversed", "Reversed; unavailable for allocation"

    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECORDED)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_cod_deposits"
    )
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-deposited_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="cod_deposit_amount_positive"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD deposit records are immutable.")
        super().save(*args, **kwargs)

    @property
    def available_amount(self):
        from django.db.models import Sum
        reserved = self.allocations.filter(
            status__in=["pending", "approved"]
        ).aggregate(total=Sum("amount"))["total"] or 0
        return self.amount - reserved

    def delete(self, *args, **kwargs):
        raise ValueError("COD deposit records cannot be deleted.")


class CODDepositEvent(models.Model):
    """Append-only evidence trail for deposit status changes."""
    deposit = models.ForeignKey(
        CODDeposit, on_delete=models.PROTECT, related_name="events"
    )
    action = models.CharField(max_length=24)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="cod_deposit_events",
    )
    note = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD deposit events are immutable.")
        if not self.note.strip():
            raise ValueError("A COD deposit event requires an audit note.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("COD deposit events cannot be deleted.")


class CODReconciliation(models.Model):
    """Two-person match between one courier declaration and one central deposit."""
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting independent Finance approval"
        APPROVED = "approved", "Approved and payment confirmed"
        REJECTED = "rejected", "Rejected"

    declaration = models.OneToOneField(
        CODCashDeclaration, on_delete=models.PROTECT, related_name="reconciliation"
    )
    # Legacy primary deposit reference retained for backwards compatibility.
    # All allocation balances are calculated from CODDepositAllocation rows.
    deposit = models.ForeignKey(
        CODDeposit, on_delete=models.PROTECT, related_name="reconciliations"
    )
    matched_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_cod_reconciliations"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="approved_cod_reconciliations",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)
    payment = models.OneToOneField(
        "payments.Payment", null=True, blank=True, on_delete=models.PROTECT,
        related_name="cod_reconciliation",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(matched_amount__gt=0), name="cod_recon_amount_positive"),
            models.CheckConstraint(
                condition=(
                    models.Q(("status", "pending"), ("approved_by__isnull", True), ("approved_at__isnull", True), ("payment__isnull", True))
                    | models.Q(("status", "approved"), ("approved_by__isnull", False), ("approved_at__isnull", False), ("payment__isnull", False))
                    | models.Q(("status", "rejected"), ("approved_by__isnull", False), ("approved_at__isnull", False), ("payment__isnull", True))
                ),
                name="cod_recon_decision_state_valid",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD reconciliation snapshots are immutable; use Finance services.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("COD reconciliation records cannot be deleted.")



class CODDepositAllocation(models.Model):
    """Immutable reservation of part of a central deposit for one COD order."""
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting independent approval"
        APPROVED = "approved", "Approved allocation"
        REJECTED = "rejected", "Rejected and released"

    reconciliation = models.ForeignKey(
        CODReconciliation, on_delete=models.PROTECT, related_name="allocations"
    )
    deposit = models.ForeignKey(
        CODDeposit, on_delete=models.PROTECT, related_name="allocations"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_cod_allocations"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="approved_cod_allocations"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)
    provider_reference_snapshot = models.CharField(max_length=160)
    statement_evidence_snapshot = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="cod_alloc_amount_positive"),
            models.UniqueConstraint(fields=["reconciliation", "deposit"], name="cod_alloc_recon_deposit_uniq"),
            models.CheckConstraint(
                condition=(
                    models.Q(("status", "pending"), ("approved_by__isnull", True), ("approved_at__isnull", True))
                    | models.Q(("status", "approved"), ("approved_by__isnull", False), ("approved_at__isnull", False))
                    | models.Q(("status", "rejected"), ("approved_by__isnull", False), ("approved_at__isnull", False))
                ),
                name="cod_alloc_decision_state_valid",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD deposit allocation snapshots are immutable; use Finance services.")
        if self.amount <= 0 or self.currency.upper() != self.deposit.currency.upper():
            raise ValueError("COD allocation amount and currency must match the deposit.")
        if not self.provider_reference_snapshot or not self.statement_evidence_snapshot:
            raise ValueError("COD allocation must snapshot deposit evidence.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("COD deposit allocations cannot be deleted.")


class CODDepositAllocationEvent(models.Model):
    """Append-only audit events for COD deposit allocation decisions."""
    allocation = models.ForeignKey(
        CODDepositAllocation, on_delete=models.PROTECT, related_name="events"
    )
    action = models.CharField(max_length=24)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cod_allocation_events"
    )
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD allocation events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("COD allocation events cannot be deleted.")


class CODReconciliationEvent(models.Model):
    """Append-only audit trail for COD cash reconciliation."""
    reconciliation = models.ForeignKey(
        CODReconciliation, on_delete=models.PROTECT, related_name="events"
    )
    action = models.CharField(max_length=32)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="cod_reconciliation_events",
    )
    note = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("COD reconciliation events are immutable.")
        if not isinstance(self.metadata, dict):
            raise ValueError("COD reconciliation event metadata must be an object.")
        allowed = {"currency", "amount", "payment_id", "payment_reference"}
        if set(self.metadata) - allowed:
            raise ValueError("COD reconciliation event metadata contains unsupported fields.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("COD reconciliation events cannot be deleted.")
