from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
import uuid


class CustomerDeliveryLocation(models.Model):
    """A customer's saved delivery address and optional consented GPS pin."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="delivery_locations",
    )
    label = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=500)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    gps_consent = models.BooleanField(default=False)
    gps_consent_at = models.DateTimeField(null=True, blank=True)
    gps_consent_version = models.CharField(max_length=24, blank=True, default="delivery-location-v1")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]

    def save(self, *args, **kwargs):
        from decimal import Decimal
        from django.core.exceptions import ValidationError

        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError("Latitude and longitude must be supplied together.")
        if self.latitude is not None:
            # Model fields may hold raw strings before the first save().
            # Normalize them so direct ORM and serializer creation behave alike.
            try:
                latitude = Decimal(str(self.latitude))
                longitude = Decimal(str(self.longitude))
            except (TypeError, ValueError, ArithmeticError):
                raise ValidationError({
                    "coordinates": "Latitude and longitude must be valid decimal numbers."
                })
            if not latitude.is_finite() or not longitude.is_finite():
                raise ValidationError({
                    "coordinates": "Latitude and longitude must be finite numbers."
                })
            if not Decimal("-90") <= latitude <= Decimal("90"):
                raise ValidationError({"latitude": "Latitude must be between -90 and 90."})
            if not Decimal("-180") <= longitude <= Decimal("180"):
                raise ValidationError({"longitude": "Longitude must be between -180 and 180."})
            self.latitude = latitude
            self.longitude = longitude
            if not self.gps_consent:
                raise ValidationError({"gps_consent": "Explicit consent is required to store GPS coordinates."})
            if not self.gps_consent_at:
                self.gps_consent_at = timezone.now()
        else:
            self.gps_consent = False
            self.gps_consent_at = None
        if not self.gps_consent:
            self.gps_consent_at = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.label or 'Delivery address'} — {self.user_id}"


class ShippingZone(models.Model):
    name = models.CharField(max_length=120)
    country_codes = models.JSONField(default=list)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Shipment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        PICKED_UP = "picked_up", "Picked up"
        IN_TRANSIT = "in_transit", "In transit"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for delivery"
        DELIVERED = "delivered", "Delivered"
        RETURNED = "returned", "Returned"
        CANCELLED = "cancelled", "Cancelled"

    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="shipment")
    carrier = models.CharField(max_length=120, blank=True, default="Local Courier")
    tracking_number = models.CharField(max_length=120, blank=True, unique=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    estimated_delivery = models.DateField(null=True, blank=True)
    actual_delivery_date = models.DateField(null=True, blank=True)

    origin_address = models.CharField(max_length=500, blank=True)
    origin_latitude = models.FloatField(null=True, blank=True)
    origin_longitude = models.FloatField(null=True, blank=True)

    destination_address = models.CharField(max_length=500, blank=True)
    destination_latitude = models.FloatField(null=True, blank=True)
    destination_longitude = models.FloatField(null=True, blank=True)

    current_latitude = models.FloatField(null=True, blank=True)
    current_longitude = models.FloatField(null=True, blank=True)
    last_location_update = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.tracking_number:
            self.tracking_number = f"EN-{uuid.uuid4().hex[:10].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Shipment {self.tracking_number} - {self.get_status_display()}"


class DeliveryProof(models.Model):
    """Staff-attested delivery record; not a substitute for a signed/photo evidence system."""

    class Method(models.TextChoices):
        RECIPIENT = "recipient", "Received by customer"
        AUTHORISED_PERSON = "authorised_person", "Received by authorised person"
        SAFE_PLACE = "safe_place", "Left at agreed safe place"

    shipment = models.OneToOneField(
        "shipping.Shipment", on_delete=models.PROTECT, related_name="delivery_proof"
    )
    recipient_name = models.CharField(max_length=120)
    method = models.CharField(max_length=24, choices=Method.choices)
    delivery_note = models.CharField(max_length=1000, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="delivery_proofs_recorded"
    )
    recorded_at = models.DateTimeField(default=timezone.now)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Delivery proof records are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Delivery proof records cannot be deleted.")

    def __str__(self):
        return f"Delivery proof for {self.shipment.tracking_number}"


class ShipmentLocation(models.Model):
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="locations")
    latitude = models.FloatField()
    longitude = models.FloatField()
    accuracy = models.FloatField(null=True, blank=True)
    address = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=30, choices=Shipment.Status.choices, default=Shipment.Status.IN_TRANSIT)
    status_note = models.CharField(max_length=255, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.shipment.tracking_number} - {self.timestamp}"


class ShipmentEvent(models.Model):
    class EventType(models.TextChoices):
        CREATED = "created", "Order Created"
        PROCESSING = "processing", "Processing Started"
        PICKED_UP = "picked_up", "Picked Up"
        DEPARTURE = "departure", "Departed"
        ARRIVAL = "arrival", "Arrived"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
        ATTEMPTED_DELIVERY = "attempted_delivery", "Delivery Attempted"
        DELIVERED = "delivered", "Delivered"
        EXCEPTION = "exception", "Exception"
        RETURNED = "returned", "Returned"
        LOST = "lost", "Lost"
        CANCELLED = "cancelled", "Cancelled"

    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="events")
    event_type = models.CharField(max_length=30, choices=EventType.choices)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=500, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    timestamp = models.DateTimeField(default=timezone.now)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="shipment_events")

    class Meta:
        ordering = ['-timestamp']

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Shipment events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Shipment events cannot be deleted.")

    def __str__(self):
        return f"{self.shipment.tracking_number} - {self.title}"


class ReturnRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        COLLECTED = "collected", "Collected from customer"
        RECEIVED = "received", "Received and inspected"
        REFUNDED = "refunded", "Refunded (legacy; use finance refund workflow)"

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="returns")
    order_item = models.ForeignKey(
        "orders.OrderItem", on_delete=models.PROTECT, null=True, blank=True,
        related_name="return_requests",
    )
    user = models.ForeignKey("users.User", on_delete=models.CASCADE)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    staff_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="reviewed_return_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="collected_return_requests",
    )
    collected_at = models.DateTimeField(null=True, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="received_return_requests",
    )
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Return request for order {self.order_id}"


class ReturnStockDisposition(models.Model):
    """Immutable supervisor decision for the final stock state of a received return."""

    class Decision(models.TextChoices):
        RESALABLE = "resalable", "Resalable — return to available stock"
        DAMAGED = "damaged", "Damaged — do not restock"
        NOT_RESTOCKABLE = "not_restockable", "Not restockable"

    return_request = models.OneToOneField(
        ReturnRequest, on_delete=models.PROTECT, related_name="stock_disposition"
    )
    decision = models.CharField(max_length=20, choices=Decision.choices)
    quantity = models.PositiveIntegerField()
    condition_notes = models.TextField()
    inspected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="return_stock_inspections",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="reviewed_return_stock_dispositions",
    )
    review_note = models.CharField(max_length=500)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="shipping_return_disposition_qty_positive",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Return stock dispositions are immutable.")
        if self.return_request_id:
            return_request = self.return_request
            if return_request.order_item_id is None:
                raise ValidationError("A return without a specific order item cannot receive a stock disposition.")
            if return_request.order_item.order_id != return_request.order_id:
                raise ValidationError("The return item must belong to the return order.")
            from django.db.models import Sum
            previously_disposed = type(self).objects.filter(
                return_request__order_item_id=return_request.order_item_id
            ).exclude(return_request_id=return_request.pk).aggregate(total=Sum("quantity"))["total"] or 0
            if previously_disposed + self.quantity > return_request.order_item.quantity:
                raise ValidationError("Cumulative disposition quantity cannot exceed the ordered item quantity.")
            if self.inspected_by_id != return_request.received_by_id:
                raise ValidationError("The inspector must match the recorded receiving operator.")
            if self.reviewed_by_id == return_request.reviewed_by_id:
                raise ValidationError("The original return-request reviewer cannot approve the stock disposition.")
        if self.inspected_by_id == self.reviewed_by_id:
            raise ValidationError("The inspector cannot approve their own stock disposition.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Return stock dispositions cannot be deleted.")

    def __str__(self):
        return f"Return #{self.return_request_id}: {self.decision} ({self.quantity})"


class SellerItemFulfilment(models.Model):
    """Seller-scoped preparation record; it never controls the whole shipment."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending acceptance"
        ACCEPTED = "accepted", "Accepted"
        PREPARING = "preparing", "Preparing"
        READY = "ready", "Ready for handover"
        HANDED_OVER = "handed_over", "Handed to fulfilment team"

    order_item = models.OneToOneField(
        "orders.OrderItem", on_delete=models.PROTECT, related_name="seller_fulfilment"
    )
    seller = models.ForeignKey(
        "sellers.SellerProfile", on_delete=models.PROTECT, related_name="item_fulfilments"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "pk"]
        indexes = [models.Index(fields=["seller", "status"], name="sh_seller_item_status_idx")]

    def __str__(self):
        return f"Seller fulfilment for order item #{self.order_item_id} ({self.status})"


class SellerItemFulfilmentEvent(models.Model):
    fulfilment = models.ForeignKey(
        SellerItemFulfilment, on_delete=models.PROTECT, related_name="events"
    )
    previous_status = models.CharField(max_length=16, blank=True)
    new_status = models.CharField(max_length=16)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="seller_item_fulfilment_events"
    )
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller item fulfilment events are immutable.")
        if self.previous_status == self.new_status:
            raise ValueError("A fulfilment event must record a status change.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller item fulfilment events cannot be deleted.")

    def __str__(self):
        return f"Item fulfilment {self.fulfilment_id}: {self.new_status}"


class ReturnRequestEvent(models.Model):
    """Append-only audit trail for every customer/staff return lifecycle action."""

    return_request = models.ForeignKey(
        ReturnRequest, on_delete=models.PROTECT, related_name="events"
    )
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=ReturnRequest.Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="return_request_events",
    )
    action = models.CharField(max_length=40)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Return request events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Return request events cannot be deleted.")

    def __str__(self):
        return f"Return #{self.return_request_id}: {self.from_status} -> {self.to_status}"


class ShipmentVerificationChallenge(models.Model):
    """Short-lived OTP challenge bound to one shipment and its customer."""
    class Purpose(models.TextChoices):
        COLLECTION = "collection", "Customer collection"
        DELIVERY = "delivery", "Delivery confirmation"

    shipment = models.ForeignKey(
        Shipment, on_delete=models.PROTECT, related_name="verification_challenges"
    )
    purpose = models.CharField(max_length=16, choices=Purpose.choices)
    code_hash = models.CharField(max_length=64)
    destination_hint = models.CharField(max_length=160, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="shipment_verification_challenges_issued",
    )
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["shipment", "purpose", "created_at"], name="ship_verify_scope_idx"),
        ]


class ShipmentVerificationEvent(models.Model):
    """Append-only audit record; never stores the OTP or raw customer QR token."""
    challenge = models.ForeignKey(
        ShipmentVerificationChallenge, on_delete=models.PROTECT,
        related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="shipment_verification_events",
    )
    purpose = models.CharField(max_length=16, choices=ShipmentVerificationChallenge.Purpose.choices)
    result = models.CharField(max_length=16, choices=[("verified", "Verified"), ("rejected", "Rejected")])
    detail = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Shipment verification events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Shipment verification events cannot be deleted.")


class DeliveryPartner(models.Model):
    """ETG-managed delivery organisation; external connectivity is not implied."""
    name = models.CharField(max_length=160)
    code = models.SlugField(max_length=80, unique=True)
    contact_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class FleetDriver(models.Model):
    partner = models.ForeignKey(DeliveryPartner, on_delete=models.PROTECT, related_name="drivers")
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="fleet_driver")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=40)
    licence_number = models.CharField(max_length=80, unique=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.partner.name})"


class FleetVehicle(models.Model):
    partner = models.ForeignKey(DeliveryPartner, on_delete=models.PROTECT, related_name="vehicles")
    registration_number = models.CharField(max_length=40, unique=True)
    vehicle_type = models.CharField(max_length=80)
    capacity_kg = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registration_number"]

    def __str__(self):
        return f"{self.registration_number} ({self.partner.name})"


class ShipmentAssignment(models.Model):
    """Historical dispatch allocation; only one active assignment per resource."""
    shipment = models.ForeignKey(Shipment, on_delete=models.PROTECT, related_name="assignments")
    partner = models.ForeignKey(DeliveryPartner, on_delete=models.PROTECT, related_name="assignments")
    driver = models.ForeignKey(FleetDriver, on_delete=models.PROTECT, related_name="assignments")
    vehicle = models.ForeignKey(FleetVehicle, on_delete=models.PROTECT, related_name="assignments")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="shipment_assignments_made")
    assigned_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)
    note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-assigned_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["shipment"], condition=models.Q(active=True), name="ship_one_active_assignment"),
            models.UniqueConstraint(fields=["driver"], condition=models.Q(active=True), name="ship_driver_one_active_job"),
            models.UniqueConstraint(fields=["vehicle"], condition=models.Q(active=True), name="ship_vehicle_one_active_job"),
        ]

    def __str__(self):
        return f"{self.shipment.tracking_number}: {self.driver.full_name} / {self.vehicle.registration_number}"


class ShipmentAssignmentEvent(models.Model):
    """Append-only audit event for dispatch allocation and reassignment."""
    assignment = models.ForeignKey(ShipmentAssignment, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="shipment_assignment_events")
    action = models.CharField(max_length=24, choices=[("assigned", "Assigned"), ("reassigned", "Reassigned"), ("released", "Released")])
    detail = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Shipment assignment events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Shipment assignment events cannot be deleted.")

class DeliveryTariff(models.Model):
    """Owner-managed, effective-dated policy inputs for road-distance delivery quotes."""

    name = models.CharField(max_length=120, unique=True)
    zone = models.ForeignKey(
        ShippingZone, null=True, blank=True, on_delete=models.PROTECT,
        related_name="delivery_tariffs",
    )
    currency = models.CharField(max_length=3, default="UGX")
    base_fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    rate_per_km = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    minimum_fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    manual_address_fee = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, help_text="Owner-set flat fee for manual-address assessment; leave blank to disable.")
    max_service_distance_km = models.DecimalField(max_digits=9, decimal_places=3)
    effective_from = models.DateField(default=timezone.localdate)
    effective_until = models.DateField(null=True, blank=True)
    active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-effective_from", "name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(base_fee__gte=0), name="ship_tariff_base_nonnegative"),
            models.CheckConstraint(condition=models.Q(rate_per_km__gte=0), name="ship_tariff_rate_nonnegative"),
            models.CheckConstraint(condition=models.Q(minimum_fee__gte=0), name="ship_tariff_min_nonnegative"),
            models.CheckConstraint(condition=models.Q(max_service_distance_km__gt=0), name="ship_tariff_maxdist_pos"),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        errors = {}
        if self.currency != (self.currency or "").upper() or len(self.currency or "") != 3:
            errors["currency"] = "Use a three-letter uppercase currency code, such as UGX."
        if self.effective_until and self.effective_until < self.effective_from:
            errors["effective_until"] = "The end date cannot be earlier than the start date."
        for field in ("base_fee", "rate_per_km", "minimum_fee", "manual_address_fee"):
            value = getattr(self, field)
            if value is not None and value < 0:
                errors[field] = "Tariff amounts cannot be negative."
        if self.max_service_distance_km is not None and self.max_service_distance_km <= 0:
            errors["max_service_distance_km"] = "Maximum service distance must be greater than zero."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        zone_name = self.zone.name if self.zone_id else "All zones"
        return f"{self.name} ({zone_name}, {self.currency})"

class ManualDeliveryAssessment(models.Model):
    """Customer request and immutable Logistics decision for a manual address.

    This record is separate from GPS road-route quotes. Approved, accepted,
    unexpired assessments can be consumed once by checkout; no measured distance
    is asserted for a manual address.
    """
    class Status(models.TextChoices):
        PENDING = "pending", "Pending logistics review"
        APPROVED = "approved", "Approved; awaiting customer acceptance"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="manual_delivery_assessments",
    )
    seller = models.ForeignKey(
        "sellers.SellerProfile", on_delete=models.PROTECT,
        related_name="manual_delivery_assessments",
    )
    delivery_location = models.ForeignKey(
        CustomerDeliveryLocation, on_delete=models.PROTECT,
        related_name="manual_delivery_assessments",
    )
    address_snapshot = models.CharField(max_length=500)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    tariff = models.ForeignKey(
        "shipping.DeliveryTariff", null=True, blank=True, on_delete=models.PROTECT,
        related_name="manual_delivery_assessments",
    )
    currency_snapshot = models.CharField(max_length=3, blank=True)
    fee_snapshot = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="manual_delivery_assessments_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=1000, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["status", "created_at"], name="ship_manual_status_created_idx")]

    def save(self, *args, **kwargs):
        if self.pk:
            old = type(self).objects.filter(pk=self.pk).values(
                "customer_id", "seller_id", "delivery_location_id", "address_snapshot",
                "tariff_id", "currency_snapshot", "fee_snapshot", "reviewed_by_id",
                "reviewed_at", "decision_note", "expires_at",
            ).first()
            if old:
                # The first review may populate the decision snapshot once.
                # After a reviewer has recorded a decision, those fields cannot change.
                locked = ("tariff_id", "currency_snapshot", "fee_snapshot", "reviewed_by_id",
                          "reviewed_at", "decision_note", "expires_at")
                if old["reviewed_at"] is not None and any(
                    old[field] != getattr(self, field) for field in locked
                ):
                    raise ValueError("Manual delivery assessment decisions are immutable.")
                if any(old[field] != getattr(self, field) for field in
                       ("customer_id", "seller_id", "delivery_location_id", "address_snapshot")):
                    raise ValueError("Manual delivery assessment scope is immutable.")
        if self.fee_snapshot is not None and self.fee_snapshot < 0:
            raise ValueError("Manual delivery assessment fee cannot be negative.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Manual delivery assessments cannot be deleted.")


class ManualDeliveryAssessmentEvent(models.Model):
    assessment = models.ForeignKey(
        ManualDeliveryAssessment, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="manual_delivery_assessment_events",
    )
    action = models.CharField(max_length=20, choices=[
        ("requested", "Requested"), ("approved", "Approved"),
        ("rejected", "Rejected"), ("accepted", "Accepted"),
        ("cancelled", "Cancelled"),
    ])
    detail = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Manual delivery assessment events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Manual delivery assessment events cannot be deleted.")


class DeliveryQuote(models.Model):
    """Immutable, customer-specific snapshot of a server-calculated seller delivery quote."""

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="enock_delivery_quotes",
    )
    seller = models.ForeignKey(
        "sellers.SellerProfile", on_delete=models.PROTECT,
        related_name="delivery_quotes",
    )
    delivery_location = models.ForeignKey(
        CustomerDeliveryLocation, on_delete=models.PROTECT,
        related_name="delivery_quotes",
    )
    tariff = models.ForeignKey(
        DeliveryTariff, on_delete=models.PROTECT,
        related_name="delivery_quotes",
    )
    # Private coordinate snapshots preserve the exact route inputs even if
    # a customer later edits a saved address or a seller relocates.
    origin_latitude = models.DecimalField(max_digits=9, decimal_places=6)
    origin_longitude = models.DecimalField(max_digits=9, decimal_places=6)
    destination_latitude = models.DecimalField(max_digits=9, decimal_places=6)
    destination_longitude = models.DecimalField(max_digits=9, decimal_places=6)
    distance_km = models.DecimalField(max_digits=10, decimal_places=3)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=3)
    base_fee_snapshot = models.DecimalField(max_digits=14, decimal_places=2)
    rate_per_km_snapshot = models.DecimalField(max_digits=14, decimal_places=2)
    minimum_fee_snapshot = models.DecimalField(max_digits=14, decimal_places=2)
    fee = models.DecimalField(max_digits=14, decimal_places=2)
    routing_provider = models.CharField(max_length=40)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["customer", "expires_at"], name="ship_quote_customer_exp_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Delivery quote snapshots are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Delivery quote snapshots cannot be deleted.")

    def __str__(self):
        return f"Delivery quote {self.reference} ({self.currency} {self.fee})"

class OrderDeliveryLeg(models.Model):
    """Immutable per-seller delivery charge attached to a customer order."""

    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT, related_name="delivery_legs"
    )
    seller = models.ForeignKey(
        "sellers.SellerProfile", on_delete=models.PROTECT, related_name="order_delivery_legs"
    )
    quote = models.OneToOneField(
        DeliveryQuote, null=True, blank=True, on_delete=models.PROTECT, related_name="order_delivery_leg"
    )
    manual_assessment = models.OneToOneField(
        ManualDeliveryAssessment, null=True, blank=True, on_delete=models.PROTECT,
        related_name="order_delivery_leg",
    )
    currency = models.CharField(max_length=3)
    distance_km = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    fee = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["order", "seller"], name="ship_order_seller_delivery_once"),
            models.CheckConstraint(
                condition=(
                    models.Q(quote__isnull=False, manual_assessment__isnull=True)
                    | models.Q(quote__isnull=True, manual_assessment__isnull=False)
                ),
                name="ship_delivery_leg_one_source",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Order delivery charge records are immutable.")
        if bool(self.quote_id) == bool(self.manual_assessment_id):
            raise ValueError("An order delivery leg must reference exactly one delivery quote or manual assessment.")
        if self.quote_id and (
            self.quote.seller_id != self.seller_id
            or self.quote.currency != self.currency
            or self.quote.distance_km != self.distance_km
            or self.quote.fee != self.fee
        ):
            raise ValueError("Order delivery charge must match its accepted quote snapshot.")
        if self.manual_assessment_id and (
            self.manual_assessment.seller_id != self.seller_id
            or self.manual_assessment.currency_snapshot != self.currency
            or self.manual_assessment.fee_snapshot != self.fee
            or self.manual_assessment.accepted_at is None
        ):
            raise ValueError("Order delivery charge must match its accepted manual assessment.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Order delivery charge records cannot be deleted.")

    def __str__(self):
        return f"Order #{self.order_id} delivery from {self.seller_id}: {self.currency} {self.fee}"



class CourierDispatchJob(models.Model):
    """A shipment offered to approved independent couriers; one courier can accept it."""

    class Status(models.TextChoices):
        OPEN = "open", "Open for acceptance"
        ACCEPTED = "accepted", "Accepted by courier"
        CANCELLED = "cancelled", "Cancelled"

    shipment = models.OneToOneField(
        Shipment, on_delete=models.PROTECT, related_name="courier_dispatch_job"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="courier_jobs_opened"
    )
    opened_at = models.DateTimeField(default=timezone.now)
    accepted_by = models.ForeignKey(
        "shipping.DeliveryPartnerApplication", null=True, blank=True,
        on_delete=models.PROTECT, related_name="accepted_jobs",
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["opened_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(status="open", accepted_by__isnull=True, accepted_at__isnull=True)
                    | models.Q(status="accepted", accepted_by__isnull=False, accepted_at__isnull=False)
                    | models.Q(status="cancelled")
                ),
                name="ship_courier_job_state_valid",
            ),
            models.UniqueConstraint(
                fields=["accepted_by"], condition=models.Q(status="accepted"),
                name="ship_courier_one_active_job",
            ),
        ]

    def __str__(self):
        return f"Courier job for {self.shipment.tracking_number} ({self.status})"


class CourierDispatchEvent(models.Model):
    """Append-only audit trail for courier job publication, acceptance and cancellation."""

    job = models.ForeignKey(CourierDispatchJob, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="courier_dispatch_events"
    )
    action = models.CharField(max_length=20, choices=[
        ("opened", "Opened"), ("accepted", "Accepted"), ("cancelled", "Cancelled")
    ])
    detail = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Courier dispatch events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Courier dispatch events cannot be deleted.")


class DeliveryPartnerApplication(models.Model):
    """Self-service application to join ETG's independent delivery network."""
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    class TransportMode(models.TextChoices):
        MOTORCYCLE = "motorcycle", "Motorcycle"
        BICYCLE = "bicycle", "Bicycle"
        CAR = "car", "Car"
        VAN = "van", "Van"
        WALKING = "walking", "Walking"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="delivery_partner_application")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=40)
    transport_mode = models.CharField(max_length=16, choices=TransportMode.choices)
    service_area = models.CharField(max_length=160)
    licence_number = models.CharField(max_length=80, blank=True)
    vehicle_registration = models.CharField(max_length=40, blank=True)
    terms_accepted = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_partner_applications_reviewed")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ["-submitted_at", "-pk"]
        constraints = [models.CheckConstraint(condition=models.Q(terms_accepted=True), name="ship_partner_terms_accepted")]

    def __str__(self):
        return f"{self.full_name} — {self.get_status_display()}"


class CourierPayoutDestination(models.Model):
    """Private, Finance-verified courier payout destination for an approved courier account."""

    class Method(models.TextChoices):
        MOBILE_MONEY = "mobile_money", "Mobile money"
        BANK = "bank", "Bank account"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Finance verification"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="courier_payout_destination",
    )
    method = models.CharField(max_length=20, choices=Method.choices)
    provider_name = models.CharField(max_length=80)
    masked_destination = models.CharField(max_length=80)
    provider_recipient_reference = models.CharField(
        max_length=180, blank=True,
        help_text="Opaque provider-issued recipient token; never a PIN, OTP or full account number.",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    verification_evidence_reference = models.CharField(max_length=180, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="verified_courier_payout_destinations",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.pk:
            old = type(self).objects.filter(pk=self.pk).values(
                "method", "provider_name", "masked_destination"
            ).first()
            if old and any(old[field] != getattr(self, field) for field in old):
                self.status = self.Status.PENDING
                self.provider_recipient_reference = ""
                self.verification_evidence_reference = ""
                self.verified_by = None
                self.verified_at = None
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"] = set(kwargs["update_fields"]) | {
                        "status", "provider_recipient_reference",
                        "verification_evidence_reference", "verified_by", "verified_at",
                    }
        self.provider_name = (self.provider_name or "").strip()
        self.masked_destination = (self.masked_destination or "").strip()
        if not self.provider_name or not self.masked_destination:
            raise ValueError("A provider name and masked payout destination are required.")
        if self.status == self.Status.VERIFIED and not all((
            self.provider_recipient_reference.strip(),
            self.verification_evidence_reference.strip(),
            self.verified_by_id, self.verified_at,
        )):
            raise ValueError("A verified courier destination requires provider reference and Finance audit evidence.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} — courier payout destination ({self.status})"


class CourierEarningRate(models.Model):
    """Owner-approved per-delivery courier compensation rate."""

    class TransportMode(models.TextChoices):
        MOTORCYCLE = "motorcycle", "Motorcycle"
        BICYCLE = "bicycle", "Bicycle"
        CAR = "car", "Car"
        VAN = "van", "Van"
        WALKING = "walking", "Walking"

    transport_mode = models.CharField(max_length=16, choices=TransportMode.choices)
    currency = models.CharField(max_length=3, default="UGX")
    amount_per_delivery = models.DecimalField(max_digits=14, decimal_places=2)
    effective_from = models.DateField(default=timezone.localdate)
    effective_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_courier_earning_rates",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="approved_courier_earning_rates",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["transport_mode", "currency", "-effective_from"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_per_delivery__gt=0), name="ship_courier_rate_positive"),
            models.UniqueConstraint(
                fields=["transport_mode", "currency", "effective_from"],
                name="ship_cour_rate_eff",
            ),
        ]

    def clean(self):
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValidationError({"currency": "Use an uppercase three-letter currency code."})
        if self.amount_per_delivery is None or self.amount_per_delivery <= 0:
            raise ValidationError({"amount_per_delivery": "Courier rate must be greater than zero."})
        if self.effective_until and self.effective_until < self.effective_from:
            raise ValidationError({"effective_until": "Rate end date cannot precede its start date."})
        if self.is_active and not (self.approved_by_id and self.approved_at):
            raise ValidationError("Only a rate with independent approval evidence can be active.")
        if self.approved_by_id and self.approved_by_id == self.created_by_id:
            raise ValidationError("The rate creator cannot approve their own rate.")

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            protected = ("transport_mode", "currency", "amount_per_delivery", "effective_from", "effective_until")
            if previous.earnings.exists() and any(
                getattr(previous, field) != getattr(self, field) for field in protected
            ):
                raise ValidationError("A courier rate used by an earning cannot be edited; create a new effective-dated rate.")
            if previous.approved_at and (
                previous.approved_by_id != self.approved_by_id
                or previous.approved_at != self.approved_at
            ):
                raise ValidationError("Courier rate approval evidence is immutable.")
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.transport_mode} — {self.currency} {self.amount_per_delivery}/delivery"


class CourierEarning(models.Model):
    """One immutable earning snapshot per delivered shipment and assigned courier."""

    class SourceType(models.TextChoices):
        FLEET = "fleet", "ETG fleet assignment"
        INDEPENDENT = "independent", "Independent courier job"

    class Status(models.TextChoices):
        ON_HOLD = "on_hold", "On hold — reconciliation required"
        PENDING_REVIEW = "pending_review", "Awaiting Finance review"
        APPROVED = "approved", "Approved for payout"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    shipment = models.OneToOneField(
        Shipment, on_delete=models.PROTECT, related_name="courier_earning"
    )
    courier_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="enock_courier_earnings",
    )
    source_type = models.CharField(max_length=16, choices=SourceType.choices)
    fleet_assignment = models.ForeignKey(
        ShipmentAssignment, null=True, blank=True, on_delete=models.PROTECT,
        related_name="courier_earnings",
    )
    dispatch_job = models.ForeignKey(
        CourierDispatchJob, null=True, blank=True, on_delete=models.PROTECT,
        related_name="courier_earnings",
    )
    delivery_proof = models.OneToOneField(
        DeliveryProof, on_delete=models.PROTECT, related_name="courier_earning"
    )
    rate = models.ForeignKey(
        CourierEarningRate, null=True, blank=True, on_delete=models.PROTECT,
        related_name="earnings",
    )
    transport_mode = models.CharField(max_length=32)
    currency = models.CharField(max_length=3, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    payment_reference = models.CharField(max_length=160, blank=True)
    payment_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ON_HOLD, db_index=True)
    hold_reason = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["courier_user", "status", "created_at"], name="ship_courier_earn_user_idx"),
            models.Index(fields=["status", "currency"], name="ship_courier_earn_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(("source_type", "fleet"), ("fleet_assignment__isnull", False), ("dispatch_job__isnull", True))
                    | models.Q(("source_type", "independent"), ("fleet_assignment__isnull", True), ("dispatch_job__isnull", False))
                ),
                name="ship_cour_earn_source",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(("status", "on_hold"))
                    | models.Q(("rate__isnull", False), ("amount__gt", 0), ("currency__gt", ""), ("payment_reference__gt", ""))
                ),
                name="ship_cour_earn_ready",
            ),
        ]

    def clean(self):
        if bool(self.fleet_assignment_id) == bool(self.dispatch_job_id):
            raise ValidationError("A courier earning must reference exactly one fleet assignment or independent job.")
        if self.source_type == self.SourceType.FLEET and self.fleet_assignment_id:
            if self.fleet_assignment.shipment_id != self.shipment_id:
                raise ValidationError("Fleet assignment must belong to this shipment.")
            if not self.fleet_assignment.driver.user_id or self.fleet_assignment.driver.user_id != self.courier_user_id:
                raise ValidationError("Courier account must match the linked assigned fleet driver.")
        if self.source_type == self.SourceType.INDEPENDENT and self.dispatch_job_id:
            if self.dispatch_job.shipment_id != self.shipment_id:
                raise ValidationError("Independent courier job must belong to this shipment.")
            if not self.dispatch_job.accepted_by_id or self.dispatch_job.accepted_by.user_id != self.courier_user_id:
                raise ValidationError("Courier account must match the accepted independent job.")
        if self.delivery_proof_id and self.delivery_proof.shipment_id != self.shipment_id:
            raise ValidationError("Delivery proof must belong to this shipment.")
        if self.status != self.Status.ON_HOLD and not all((
            self.rate_id, self.amount and self.amount > 0,
            self.currency, self.payment_reference,
        )):
            raise ValidationError("A payable courier earning requires an approved rate and verified payment snapshot.")
        if self.rate_id and (
            self.rate.transport_mode != self.transport_mode
            or self.rate.currency != self.currency
            or self.rate.amount_per_delivery != self.amount
            or not self.rate.is_active
            or not self.rate.approved_by_id
            or not self.rate.approved_at
        ):
            raise ValidationError("Courier earning must match an active, independently approved rate snapshot.")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Courier earning snapshots are immutable; use the Finance workflow.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Courier earning records cannot be deleted.")

    def __str__(self):
        return f"Courier earning for shipment #{self.shipment_id} ({self.status})"



class DeliveryCostAllocation(models.Model):
    """Finance-reviewed bridge between a paid seller delivery leg and courier cost."""

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting Finance approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    delivery_leg = models.ForeignKey(
        OrderDeliveryLeg, on_delete=models.PROTECT, related_name="cost_allocations"
    )
    courier_earning = models.ForeignKey(
        CourierEarning, on_delete=models.PROTECT, related_name="delivery_cost_allocations"
    )
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="delivery_cost_allocations_created"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="delivery_cost_allocations_reviewed",
    )
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["delivery_leg", "courier_earning"], name="ship_delivery_courier_pair_once"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="ship_delivery_cost_alloc_positive"),
            models.CheckConstraint(
                condition=(
                    models.Q(status="pending", reviewed_by__isnull=True, reviewed_at__isnull=True)
                    | models.Q(status__in=["approved", "rejected"], reviewed_by__isnull=False, reviewed_at__isnull=False)
                ),
                name="ship_delivery_cost_alloc_review_state",
            ),
        ]

    def clean(self):
        if not self.currency or len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValidationError({"currency": "Use a three-letter currency code."})
        if self.delivery_leg_id and self.courier_earning_id:
            if self.delivery_leg.currency != self.currency or self.courier_earning.currency != self.currency:
                raise ValidationError("Allocation currency must match both source records.")
            if self.delivery_leg.order_id != self.courier_earning.shipment.order_id:
                raise ValidationError("Courier earning shipment must belong to the same customer order.")
        if self.status == self.Status.PENDING and any((self.reviewed_by_id, self.reviewed_at)):
            raise ValidationError("Pending allocations cannot have review evidence.")
        if self.status != self.Status.PENDING and not all((self.reviewed_by_id, self.reviewed_at)):
            raise ValidationError("A decided allocation requires reviewer and timestamp.")
        if self.reviewed_by_id and self.reviewed_by_id == self.created_by_id:
            raise ValidationError("Allocation creator cannot approve or reject their own allocation.")

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            protected = ("delivery_leg_id", "courier_earning_id", "currency", "amount", "created_by_id", "created_at")
            if any(getattr(previous, field) != getattr(self, field) for field in protected):
                raise ValidationError("Allocation source and amount snapshots are immutable.")
            if previous.status != self.Status.PENDING:
                raise ValidationError("A decided allocation is immutable.")
            if self.status == self.Status.PENDING:
                raise ValidationError("Use the Finance decision service to decide an allocation.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Delivery cost allocations cannot be deleted.")


class DeliveryCostAllocationEvent(models.Model):
    """Append-only evidence for delivery-cost allocation decisions."""

    allocation = models.ForeignKey(
        DeliveryCostAllocation, on_delete=models.PROTECT, related_name="events"
    )
    action = models.CharField(max_length=24)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="delivery_cost_allocation_events",
    )
    detail = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Allocation events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Allocation events cannot be deleted.")


class CourierEarningEvent(models.Model):
    """Append-only operational and Finance history for a courier earning."""

    earning = models.ForeignKey(CourierEarning, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=32)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="courier_earning_events",
    )
    detail = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Courier earning events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Courier earning events cannot be deleted.")
