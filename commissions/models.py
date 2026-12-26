from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


CENT = Decimal("0.01")


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


class Commission(models.Model):
    """A commission ledger entry for one seller and one order."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        PAID = "paid", "Paid to seller"
        CANCELLED = "cancelled", "Cancelled"

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="seller_commissions",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="buyer_commissions",
    )
    order_reference = models.CharField(max_length=100)
    currency = models.CharField(max_length=8, default="UGX")
    order_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
        help_text="Rate from the approved partner agreement; no default rate is assumed.",
    )
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    seller_earnings = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["seller", "order_reference"],
                name="unique_commission_per_seller_order",
            ),
        ]
        indexes = [
            models.Index(fields=["seller", "status"]),
            models.Index(fields=["created_at"]),
        ]

    def calculate_totals(self):
        self.order_amount = money(self.order_amount)
        self.commission_amount = money(
            self.order_amount * self.commission_rate / Decimal("100")
        )
        self.seller_earnings = money(self.order_amount - self.commission_amount)

    def save(self, *args, **kwargs):
        self.calculate_totals()
        if self.status == self.Status.PAID and self.paid_at is None:
            self.paid_at = timezone.now()
        elif self.status != self.Status.PAID:
            self.paid_at = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_reference} — {self.commission_amount} {self.currency}"


class CommissionEntry(models.Model):
    """Immutable order-item commission snapshot; never represents cash settlement."""

    class EligibilityEvent(models.TextChoices):
        PAYMENT_CONFIRMED = "payment_confirmed", "Verified payment"
        COD_DELIVERED = "cod_delivered", "Cash-on-delivery delivered"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved for payout review"

    order_item = models.OneToOneField(
        "orders.OrderItem",
        on_delete=models.PROTECT,
        related_name="commission_entry",
    )
    seller = models.ForeignKey(
        "sellers.SellerProfile",
        on_delete=models.PROTECT,
        related_name="commission_entries",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="commission_entries_as_buyer",
    )
    order_reference = models.CharField(max_length=100)
    currency = models.CharField(max_length=3)
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
    )
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2)
    seller_net_amount = models.DecimalField(max_digits=14, decimal_places=2)
    eligibility_event = models.CharField(max_length=24, choices=EligibilityEvent.choices)
    idempotency_key = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_commission_entries",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["seller", "status"], name="comm_entry_seller_status_idx"),
            models.Index(fields=["order_reference"], name="comm_entry_order_ref_idx"),
        ]

    def save(self, *args, **kwargs):
        immutable_fields = (
            "order_item_id", "seller_id", "buyer_id", "order_reference",
            "currency", "gross_amount", "commission_rate", "commission_amount",
            "seller_net_amount", "eligibility_event", "idempotency_key",
        )
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            if any(getattr(original, field) != getattr(self, field) for field in immutable_fields):
                from django.core.exceptions import ValidationError
                raise ValidationError("Commission snapshot fields are immutable.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_reference} — {self.seller.store_name} — {self.commission_amount} {self.currency}"


class RefundAdjustment(models.Model):
    """Append-only, provider-confirmed refund allocation against a commission entry."""

    commission_entry = models.ForeignKey(
        CommissionEntry, on_delete=models.PROTECT, related_name="refund_adjustments"
    )
    refund_request = models.OneToOneField(
        "orders.RefundRequest", on_delete=models.PROTECT, null=True, blank=True,
        related_name="confirmed_adjustment",
    )
    refund_reference = models.CharField(max_length=180)
    provider_reference = models.CharField(max_length=180, unique=True)
    evidence_reference = models.CharField(max_length=180)
    reason = models.TextField()
    currency = models.CharField(max_length=3)
    refunded_gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    commission_reversal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    seller_net_reversal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    idempotency_key = models.CharField(max_length=100, unique=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="processed_refund_adjustments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["commission_entry", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            from django.core.exceptions import ValidationError
            raise ValidationError("Refund adjustment records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("Refund adjustment records cannot be deleted.")

    def __str__(self):
        return f"{self.refund_reference} — {self.refunded_gross_amount} {self.currency}"
