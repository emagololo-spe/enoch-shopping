
from decimal import Decimal
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models


class SellerProfile(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending verification"
        VERIFIED = "verified", "Verified"
        SUSPENDED = "suspended", "Suspended"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="seller_profile",
    )
    store_name = models.CharField(max_length=180, unique=True)
    store_slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    country_code = models.CharField(max_length=2, default="UG")
    default_currency = models.CharField(max_length=3, default="UGX")

    # Seller collection point used for delivery quotations. Coordinates are
    # seller-submitted and must be verified before they can be billed against.
    store_address = models.CharField(max_length=500, blank=True)
    store_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    store_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    store_location_verified = models.BooleanField(default=False)
    store_location_verified_at = models.DateTimeField(null=True, blank=True)
    store_location_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="verified_seller_store_locations",
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
    )

    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("5.00"),
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
        help_text="Commission percentage for this seller.",
    )

    commission_agreement_reference = models.CharField(
        max_length=180, blank=True,
        help_text="Reference to the seller-accepted commission agreement or signed document.",
    )

    commission_agreement_approved = models.BooleanField(
        default=False,
        help_text="Only enable after the seller has accepted the recorded commission rate.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # Any seller edit to the collection point invalidates prior verification.
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values(
                "store_address", "store_latitude", "store_longitude"
            ).first()
            if previous and any(previous[field] != getattr(self, field) for field in previous):
                self.store_location_verified = False
                self.store_location_verified_at = None
                self.store_location_verified_by = None
        if (self.store_latitude is None) != (self.store_longitude is None):
            raise ValueError("Store latitude and longitude must be supplied together.")
        if self.store_latitude is not None:
            try:
                latitude = Decimal(str(self.store_latitude))
                longitude = Decimal(str(self.store_longitude))
            except Exception as exc:
                raise ValueError("Store coordinates must be valid decimal numbers.") from exc
            if not latitude.is_finite() or not longitude.is_finite():
                raise ValueError("Store coordinates must be finite numbers.")
            if not Decimal("-90") <= latitude <= Decimal("90"):
                raise ValueError("Store latitude is outside the valid range.")
            if not Decimal("-180") <= longitude <= Decimal("180"):
                raise ValueError("Store longitude is outside the valid range.")
            self.store_latitude = latitude
            self.store_longitude = longitude
        if self.store_location_verified and (
            self.store_latitude is None or not self.store_address.strip()
            or not self.store_location_verified_at or not self.store_location_verified_by_id
        ):
            raise ValueError("A verified store location requires coordinates, address and verification audit details.")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.store_name


class SellerPayout(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    seller = models.ForeignKey(
        SellerProfile,
        on_delete=models.PROTECT,
        related_name="payouts",
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="UGX")
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
    )
    provider_reference = models.CharField(max_length=180, blank=True)
    payout_method = models.CharField(max_length=32, default="manual")
    destination_reference = models.CharField(
        max_length=180, blank=True,
        help_text="Masked account/mobile-money reference only; never store PINs or full credentials.",
    )
    destination_verified_at = models.DateTimeField(
        null=True, blank=True,
        help_text="Snapshot of Finance verification time; re-verification invalidates this payout request.",
    )
    idempotency_key = models.CharField(max_length=100, unique=True, default=uuid.uuid4, editable=False)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="reviewed_seller_payouts",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    settlement_evidence_reference = models.CharField(max_length=180, blank=True)
    refund_reconciliation_reference = models.CharField(max_length=180, blank=True)
    settled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="settled_seller_payouts",
    )
    settled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    def save(self, *args, **kwargs):
        # Enforce core payout invariants for API, admin and internal callers.
        # API validation alone is insufficient because staff tools can write
        # model instances directly.
        try:
            payout_amount = Decimal(str(self.amount))
        except Exception as exc:
            raise ValueError("A seller payout amount must be a valid monetary value.") from exc
        if not payout_amount.is_finite() or payout_amount <= 0:
            raise ValueError("A seller payout amount must be a finite positive value.")
        self.amount = payout_amount
        if (
            len(self.currency) != 3
            or not self.currency.isascii()
            or not self.currency.isalpha()
            or self.currency != self.currency.upper()
        ):
            raise ValueError("Payout currency must be an uppercase three-letter code.")

        if self.status == self.Status.PAID:
            if not self.provider_reference.strip() or not self.settlement_evidence_reference.strip():
                raise ValueError("A payout cannot be marked paid without settlement and evidence references.")
            if not self.refund_reconciliation_reference.strip():
                raise ValueError("A payout cannot be marked paid before refund reconciliation is documented.")
            if not self.settled_by_id or not self.settled_at:
                raise ValueError("A payout cannot be marked paid without settlement audit details.")
            self.paid_at = self.settled_at
        elif self.status != self.Status.PAID:
            self.paid_at = None
        super().save(*args, **kwargs)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.seller.store_name} — "
            f"{self.amount} {self.currency}"
        )



class SellerPayoutEvent(models.Model):
    """Append-only application audit record for a seller payout lifecycle event."""

    class EventType(models.TextChoices):
        REQUESTED = "requested", "Requested"
        STATUS_CHANGED = "status_changed", "Status changed"

    payout = models.ForeignKey(
        SellerPayout,
        on_delete=models.PROTECT,
        related_name="events",
    )
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    previous_status = models.CharField(max_length=12, blank=True)
    new_status = models.CharField(max_length=12)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="seller_payout_events",
    )
    note = models.CharField(
        max_length=500,
        blank=True,
        help_text="Operational note only. Do not include account credentials or full payment details.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller payout audit events are immutable.")
        if self.event_type == self.EventType.REQUESTED:
            if self.previous_status or self.new_status != SellerPayout.Status.PENDING:
                raise ValueError("A payout request event must record the initial pending status.")
        elif self.event_type == self.EventType.STATUS_CHANGED:
            if not self.previous_status or self.previous_status == self.new_status:
                raise ValueError("A status-change event must record two different statuses.")
        else:
            raise ValueError("Unsupported seller payout event type.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller payout audit events cannot be deleted.")

    def __str__(self):
        return f"Payout {self.payout_id}: {self.event_type} ({self.new_status})"


class SellerPayoutDestination(models.Model):
    """Private, Finance-verified seller payout destination; never stores a raw account number."""

    class Method(models.TextChoices):
        MOBILE_MONEY = "mobile_money", "Mobile money"
        BANK = "bank", "Bank account"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Finance verification"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    seller = models.OneToOneField(
        SellerProfile, on_delete=models.PROTECT, related_name="payout_destination"
    )
    method = models.CharField(max_length=20, choices=Method.choices)
    provider_name = models.CharField(max_length=80)
    masked_destination = models.CharField(
        max_length=80,
        help_text="Masked display only, e.g. +256 7** *** 1234 or account ending 1234.",
    )
    provider_recipient_reference = models.CharField(
        max_length=180, blank=True,
        help_text="Opaque provider-issued recipient token; never a PIN, OTP or full account number.",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    verification_evidence_reference = models.CharField(max_length=180, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="verified_seller_payout_destinations",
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
            raise ValueError("A verified seller destination requires provider reference and Finance audit evidence.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.seller.store_name} — {self.method} ({self.status})"


class SellerVerificationEvent(models.Model):
    """Append-only seller verification decision and evidence checklist history."""

    seller = models.ForeignKey(
        SellerProfile, on_delete=models.PROTECT, related_name="verification_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_verification_events",
    )
    previous_status = models.CharField(max_length=12, blank=True)
    new_status = models.CharField(max_length=12, choices=SellerProfile.Status.choices)
    reason = models.CharField(max_length=1000)
    identity_checked = models.BooleanField(default=False)
    business_checked = models.BooleanField(default=False)
    contact_checked = models.BooleanField(default=False)
    location_checked = models.BooleanField(default=False)
    evidence_reference = models.CharField(max_length=180, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller verification events are immutable.")
        if not self.reason.strip():
            raise ValueError("A seller verification decision requires a reason.")
        if self.new_status == SellerProfile.Status.VERIFIED and not all((
            self.identity_checked, self.business_checked, self.contact_checked,
            self.location_checked, self.evidence_reference.strip(),
        )):
            raise ValueError("Verification requires identity, business, contact and location checks plus evidence.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller verification events cannot be deleted.")


class SellerAppeal(models.Model):
    """Seller-facing appeal against suspension or a verification decision."""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        IN_REVIEW = "in_review", "In review"
        UPHELD = "upheld", "Decision upheld"
        REINSTATED = "reinstated", "Seller reinstated"
        CLOSED = "closed", "Closed"

    seller = models.ForeignKey(
        SellerProfile, on_delete=models.PROTECT, related_name="appeals"
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="submitted_seller_appeals",
    )
    reason = models.CharField(max_length=1500)
    evidence_reference = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="reviewed_seller_appeals",
    )
    decision_note = models.CharField(max_length=1500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["seller"],
                condition=models.Q(status__in=["submitted", "in_review"]),
                name="one_open_seller_appeal",
            )
        ]

    def save(self, *args, **kwargs):
        if not self.reason.strip():
            raise ValueError("An appeal reason is required.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller appeal records cannot be deleted.")


class SellerAppealEvent(models.Model):
    appeal = models.ForeignKey(
        SellerAppeal, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_appeal_events",
    )
    previous_status = models.CharField(max_length=12, blank=True)
    new_status = models.CharField(max_length=12, choices=SellerAppeal.Status.choices)
    note = models.CharField(max_length=1500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller appeal events are immutable.")
        if self.previous_status == self.new_status:
            raise ValueError("An appeal event must record a status change.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller appeal events cannot be deleted.")


class SellerCaseEvidence(models.Model):
    """Private malware-scanned evidence attached to a seller appeal."""

    class EvidenceType(models.TextChoices):
        IDENTITY = "identity", "Identity evidence"
        BUSINESS = "business", "Business evidence"
        CONTACT = "contact", "Contact evidence"
        LOCATION = "location", "Location evidence"
        OTHER = "other", "Other supporting evidence"

    seller = models.ForeignKey(
        SellerProfile, on_delete=models.PROTECT, related_name="case_evidence"
    )
    appeal = models.ForeignKey(
        SellerAppeal, on_delete=models.PROTECT, related_name="evidence_files"
    )
    asset = models.OneToOneField(
        "integrations.GeneralMediaAsset", on_delete=models.PROTECT,
        related_name="seller_case_evidence",
    )
    evidence_type = models.CharField(max_length=16, choices=EvidenceType.choices)
    description = models.CharField(max_length=500, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="uploaded_seller_case_evidence",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("seller", "created_at"), name="seller_evidence_owner_idx"),
            models.Index(fields=("appeal", "created_at"), name="seller_evidence_appeal_idx"),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.appeal_id and self.seller_id and self.appeal.seller_id != self.seller_id:
            raise ValidationError("Evidence must belong to the same seller as its appeal.")
        if self.asset_id:
            if self.asset.asset_type != "seller_evidence":
                raise ValidationError("The media asset is not registered as seller evidence.")
            if self.asset.owner_id != self.seller.user_id:
                raise ValidationError("The private evidence asset owner does not match the seller.")
            if self.asset.parent_type != "seller_appeal" or self.asset.parent_id != self.appeal_id:
                raise ValidationError("The private evidence asset must be bound to this seller appeal.")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller evidence records are immutable; upload a new version instead.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller evidence records cannot be deleted.")


class SellerCaseEvidenceEvent(models.Model):
    """Append-only evidence upload audit; never stores file contents or private keys."""

    evidence = models.ForeignKey(
        SellerCaseEvidence, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_case_evidence_events",
    )
    action = models.CharField(max_length=16, default="uploaded")
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller evidence events are immutable.")
        if self.action != "uploaded":
            raise ValueError("Unsupported seller evidence event.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller evidence events cannot be deleted.")


class SellerCaseEvidenceAccessEvent(models.Model):
    """Append-only record of an authorised private evidence download."""

    evidence = models.ForeignKey(
        SellerCaseEvidence, on_delete=models.PROTECT, related_name="access_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_case_evidence_access_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("evidence", "created_at"), name="seller_evidence_access_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller evidence access events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller evidence access events cannot be deleted.")


class SellerCaseReview(models.Model):
    """One current assigned investigation per seller; Group Owner retains final authority."""

    class Status(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        SUBMITTED = "submitted", "Findings submitted"

    seller = models.OneToOneField(
        SellerProfile, on_delete=models.PROTECT, related_name="case_review"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="assigned_seller_case_reviews",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_case_reviews_assigned",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ASSIGNED)
    findings = models.CharField(max_length=3000, blank=True)
    recommendation = models.CharField(
        max_length=20,
        choices=[
            ("verify", "Recommend verification"),
            ("maintain", "Recommend maintaining current status"),
            ("suspend", "Recommend suspension"),
            ("reassess", "Recommend further assessment"),
        ],
        blank=True,
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.status == self.Status.SUBMITTED and (
            not self.findings.strip() or not self.recommendation or not self.submitted_at
        ):
            raise ValueError("Submitted seller case findings require a recommendation, findings and timestamp.")
        if self.status == self.Status.SUBMITTED and self.recommendation not in {
            choice[0] for choice in self._meta.get_field("recommendation").choices
        }:
            raise ValueError("Choose a valid seller case recommendation.")
        if self.status == self.Status.ASSIGNED and (self.findings or self.recommendation or self.submitted_at):
            raise ValueError("An assigned seller case cannot contain submitted findings.")
        super().save(*args, **kwargs)


class SellerCaseReviewEvent(models.Model):
    """Append-only record of case assignment, reassignment and investigation submission."""

    class EventType(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        REASSIGNED = "reassigned", "Reassigned"
        SUBMITTED = "submitted", "Findings submitted"

    seller = models.ForeignKey(
        SellerProfile, on_delete=models.PROTECT, related_name="case_review_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_case_review_events",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="seller_case_review_event_targets",
    )
    event_type = models.CharField(max_length=12, choices=EventType.choices)
    note = models.CharField(max_length=1000, blank=True)
    findings_snapshot = models.CharField(max_length=3000, blank=True)
    recommendation_snapshot = models.CharField(
        max_length=20,
        choices=[
            ("verify", "Recommend verification"),
            ("maintain", "Recommend maintaining current status"),
            ("suspend", "Recommend suspension"),
            ("reassess", "Recommend further assessment"),
        ],
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Seller case review events are immutable.")
        if self.event_type not in self.EventType.values:
            raise ValueError("Unsupported seller case review event.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Seller case review events cannot be deleted.")
