from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        PROCESSING = "processing", "Processing"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"
        REFUND_REQUESTED = "refund_requested", "Refund requested"
        REFUNDED = "refunded", "Refunded"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    currency = models.CharField(max_length=10, default="UGX")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    shipping_fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    shipping_address = models.TextField(blank=True)
    shipping_country = models.CharField(max_length=100, blank=True)
    payment_method = models.CharField(max_length=50, default="cash_on_delivery")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT)
    product_name = models.CharField(max_length=250)
    seller_name = models.CharField(max_length=200, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    quantity = models.PositiveIntegerField()


class RefundRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved; awaiting provider refund"
        REJECTED = "rejected", "Rejected"
        REFUNDED = "refunded", "Provider-confirmed refund recorded"

    order_item = models.ForeignKey(OrderItem, on_delete=models.PROTECT, related_name="refund_requests")
    return_request = models.OneToOneField(
        "shipping.ReturnRequest", on_delete=models.PROTECT, null=True, blank=True,
        related_name="refund_request",
    )
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="refund_requests")
    requested_amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="reviewed_refund_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["customer", "status"], name="orders_ref_customer_status_idx"),
            models.Index(fields=["status", "created_at"], name="orders_ref_status_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(requested_amount__gt=0),
                name="orders_refund_amount_positive",
            ),
        ]

    def __str__(self):
        return f"Refund request #{self.pk} — order item {self.order_item_id}"


class RefundDispute(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        CUSTOMER_UPHELD = "customer_upheld", "Customer decision upheld"
        FINANCE_UPHELD = "finance_upheld", "Finance decision upheld"

    refund_request = models.OneToOneField(
        RefundRequest, on_delete=models.PROTECT, related_name="dispute"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="refund_disputes"
    )
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    resolution_note = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="resolved_refund_disputes",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    response_due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="orders_disp_status_date_idx"),
            models.Index(fields=["customer", "created_at"], name="orders_disp_customer_date_idx"),
        ]

    def __str__(self):
        return f"Dispute for refund #{self.refund_request_id}"


class RefundDisputeEvent(models.Model):
    dispute = models.ForeignKey(
        RefundDispute, on_delete=models.PROTECT, related_name="events"
    )
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=RefundDispute.Status.choices)
    action = models.CharField(max_length=48)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="refund_dispute_events",
    )
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Refund dispute events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Refund dispute events cannot be deleted.")


class RefundRequestEvent(models.Model):
    """Append-only audit history for customer and finance refund decisions."""

    refund_request = models.ForeignKey(
        RefundRequest, on_delete=models.PROTECT, related_name="events"
    )
    from_status = models.CharField(max_length=16, blank=True)
    to_status = models.CharField(max_length=16, choices=RefundRequest.Status.choices)
    action = models.CharField(max_length=48)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="refund_request_events",
    )
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Refund request events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Refund request events cannot be deleted.")

    def __str__(self):
        return f"Refund #{self.refund_request_id}: {self.from_status} -> {self.to_status}"


class OrderTaxSnapshot(models.Model):
    """Immutable record of the tax assessment state captured when an order is placed."""

    class Status(models.TextChoices):
        NOT_CONFIGURED = "not_configured", "Not configured"
        ASSESSED = "assessed", "Assessed"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    order = models.OneToOneField(
        "orders.Order", on_delete=models.PROTECT, related_name="tax_snapshot"
    )
    jurisdiction_country = models.CharField(max_length=100)
    currency = models.CharField(max_length=10)
    taxable_subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    taxable_shipping = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_CONFIGURED)
    rule_code = models.CharField(max_length=48, blank=True)
    rule_name = models.CharField(max_length=160, blank=True)
    tax_type = models.CharField(max_length=16, blank=True)
    rate = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    is_inclusive = models.BooleanField(default=False)
    source_reference = models.CharField(max_length=240, blank=True)
    evidence_reference = models.CharField(max_length=240, blank=True)
    assessment_note = models.TextField(blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(taxable_subtotal__gte=0), name="orders_tax_subtotal_nonnegative"),
            models.CheckConstraint(condition=models.Q(taxable_shipping__gte=0), name="orders_tax_shipping_nonnegative"),
            models.CheckConstraint(condition=models.Q(tax_amount__gte=0), name="orders_tax_amount_nonnegative"),
        ]

    def clean(self):
        if self.status == self.Status.ASSESSED:
            required = {
                "rule_code": self.rule_code, "rule_name": self.rule_name,
                "tax_type": self.tax_type, "source_reference": self.source_reference,
                "evidence_reference": self.evidence_reference,
            }
            errors = {
                field: "An assessed tax snapshot requires approved rule and evidence details."
                for field, value in required.items() if not value or not value.strip()
            }
            if self.rate is None or self.rate < 0 or self.rate > 100:
                errors["rate"] = "An assessed tax snapshot requires a rate from 0 to 100."
            if errors:
                raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and OrderTaxSnapshot.objects.filter(pk=self.pk).exists():
            raise ValidationError("Order tax snapshots are immutable.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Order tax snapshots cannot be deleted.")

    def __str__(self):
        return f"Tax snapshot for order #{self.order_id} ({self.status})"



class StockReservation(models.Model):
    class State(models.TextChoices):
        ACTIVE = "active", "Active"
        CONSUMED = "consumed", "Consumed"
        RELEASED = "released", "Released"

    order_item = models.OneToOneField(
        OrderItem, on_delete=models.PROTECT, related_name="stock_reservation"
    )
    quantity = models.PositiveIntegerField()
    state = models.CharField(max_length=12, choices=State.choices, default=State.ACTIVE)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    release_reason = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="orders_reservation_qty_positive"),
        ]

    def __str__(self):
        return f"Stock reservation for order item #{self.order_item_id} ({self.state})"


class StockReservationEvent(models.Model):
    class EventType(models.TextChoices):
        CONSUMED = "consumed", "Consumed"
        RELEASED = "released", "Released"

    reservation = models.ForeignKey(
        StockReservation, on_delete=models.PROTECT, related_name="events"
    )
    event_type = models.CharField(max_length=12, choices=EventType.choices)
    reason = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Stock reservation events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Stock reservation events cannot be deleted.")
