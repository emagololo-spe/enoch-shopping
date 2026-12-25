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
