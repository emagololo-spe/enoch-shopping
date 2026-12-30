from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class IntegrationProvider(models.Model):
    class Category(models.TextChoices):
        SOCIAL = "social", "Social platforms"
        MESSAGING = "messaging", "Messaging"
        PRODUCTIVITY = "productivity", "Productivity and cloud"
        DEVELOPER = "developer", "Developer tools"
        COMMERCE = "commerce", "Commerce platforms"
        MEETINGS = "meetings", "Meetings and collaboration"
        PAYMENTS = "payments", "Payments"
        LOGISTICS = "logistics", "Logistics"
        OTHER = "other", "Other"

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices)
    description = models.CharField(max_length=240, blank=True)
    website_url = models.URLField(blank=True)
    documentation_url = models.URLField(blank=True)
    is_listed = models.BooleanField(default=True)
    is_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("category", "name")

    def __str__(self):
        return self.name



class BroadcastStation(models.Model):
    """Curated public TV/radio directory; listing never implies ETG partnership."""
    class MediaType(models.TextChoices):
        TELEVISION = "tv", "Television"
        RADIO = "radio", "Radio"

    name = models.CharField(max_length=160)
    country = models.CharField(max_length=80)
    language = models.CharField(max_length=80, blank=True)
    media_type = models.CharField(max_length=8, choices=MediaType.choices)
    website_url = models.URLField(blank=True)
    public_stream_url = models.URLField(blank=True, help_text="Publisher-provided public stream only; never enter private or restricted URLs.")
    is_verified = models.BooleanField(default=False)
    is_listed = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    editorial_note = models.CharField(max_length=300, blank=True, help_text="Internal note; never shown publicly.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("country", "media_type", "name")
        indexes = [models.Index(fields=("is_listed", "is_verified", "country"), name="broadcast_public_idx")]

    def save(self, *args, **kwargs):
        from django.utils import timezone
        if not self.is_verified:
            self.is_listed = False
            self.verified_at = None
        elif self.verified_at is None:
            self.verified_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.country})"


class IntegrationConnection(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        AVAILABLE = "available", "Available to configure"
        CREDENTIALS_PENDING = "credentials_pending", "Credentials pending"
        DISCONNECTED = "disconnected", "Disconnected"
        CONNECTED = "connected", "Connected and verified"
        ERROR = "error", "Needs attention"

    provider = models.OneToOneField(IntegrationProvider, on_delete=models.CASCADE, related_name="connection")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PLANNED)
    credential_reference = models.CharField(max_length=120, blank=True, help_text="Environment-variable or secrets-manager key name only. Never paste a secret here.")
    configuration_note = models.CharField(max_length=500, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    health_status = models.CharField(max_length=16, choices=(("unknown", "Not yet checked"), ("healthy", "Healthy"), ("degraded", "Degraded")), default="unknown")
    last_health_check_at = models.DateTimeField(null=True, blank=True)
    consecutive_health_failures = models.PositiveSmallIntegerField(default=0)
    last_health_error_code = models.CharField(max_length=48, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="updated_integrations")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("provider__category", "provider__name")

    def __str__(self):
        return f"{self.provider.name}: {self.get_status_display()}"

    def save(self, *args, **kwargs):
        if self.status == self.Status.CONNECTED and (not self.last_verified_at or not getattr(self, "_verified_by_service", False)):
            raise ValueError("A connection can only be marked connected by a successful provider verification service.")
        super().save(*args, **kwargs)
        if hasattr(self, "_verified_by_service"):
            del self._verified_by_service


class PartnerOrganisation(models.Model):
    class Status(models.TextChoices):
        PROSPECT = "prospect", "Prospective"
        UNDER_REVIEW = "under_review", "Under review"
        VERIFIED = "verified", "Verified partner"
        SUSPENDED = "suspended", "Suspended"

    name = models.CharField(max_length=160, unique=True)
    country = models.CharField(max_length=80, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    website_url = models.URLField(blank=True)
    public_summary = models.CharField(max_length=320, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROSPECT)
    is_public = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)

    def save(self, *args, **kwargs):
        if self.status != self.Status.VERIFIED:
            self.verified_at = None
            self.is_public = False
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class PartnershipEnquiry(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        REVIEWING = "reviewing", "Reviewing"
        CONTACTED = "contacted", "Contacted"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    class Type(models.TextChoices):
        TECHNOLOGY = "technology", "Technology"
        DISTRIBUTION = "distribution", "Distribution"
        SUPPLY = "supply", "Supply and sourcing"
        INVESTMENT = "investment", "Investment"
        LOGISTICS = "logistics", "Logistics"
        EDUCATION = "education", "Education and research"
        OTHER = "other", "Other"

    contact_name = models.CharField(max_length=120)
    email = models.EmailField()
    organisation_name = models.CharField(max_length=160)
    country = models.CharField(max_length=80)
    partnership_type = models.CharField(max_length=20, choices=Type.choices)
    message = models.TextField(max_length=2000)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NEW)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_partnership_enquiries")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.organisation_name} — {self.get_partnership_type_display()}"


class TradeOpportunity(models.Model):
    class Kind(models.TextChoices):
        IMPORT = "import", "Import opportunity"
        EXPORT = "export", "Export opportunity"
        DISTRIBUTION = "distribution", "Distribution opportunity"
        INVESTMENT = "investment", "Investment opportunity"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        REVIEW = "review", "Under review"
        PUBLISHED = "published", "Published"
        CLOSED = "closed", "Closed"

    title = models.CharField(max_length=180)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    product_or_sector = models.CharField(max_length=120)
    origin_country = models.CharField(max_length=80)
    destination_country = models.CharField(max_length=80)
    summary = models.CharField(max_length=360)
    description = models.TextField(max_length=4000)
    quantity_and_terms = models.CharField(max_length=240, blank=True)
    indicative_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    contact_email = models.EmailField(blank=True, help_text="Private; visible only to authorised staff.")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    is_public = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_trade_opportunities")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-published_at", "-created_at")
        indexes = [models.Index(fields=("status", "is_public", "published_at"), name="trade_public_date_idx")]

    def save(self, *args, **kwargs):
        from django.utils import timezone
        if self.status != self.Status.PUBLISHED or not self.is_public:
            self.is_public = False
        else:
            if self.published_at is None:
                self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class TradeEnquiry(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        REVIEWING = "reviewing", "Reviewing"
        CONTACTED = "contacted", "Contacted"
        QUALIFIED = "qualified", "Qualified"
        DECLINED = "declined", "Declined"

    opportunity = models.ForeignKey(TradeOpportunity, null=True, blank=True, on_delete=models.SET_NULL, related_name="enquiries")
    contact_name = models.CharField(max_length=120)
    email = models.EmailField()
    organisation_name = models.CharField(max_length=160, blank=True)
    country = models.CharField(max_length=80)
    enquiry_type = models.CharField(max_length=20, choices=TradeOpportunity.Kind.choices)
    message = models.TextField(max_length=2000)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NEW)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_trade_enquiries")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.contact_name} — {self.get_enquiry_type_display()}"


class TradePartyProfile(models.Model):
    class PartyType(models.TextChoices):
        SUPPLIER = "supplier", "Supplier"
        BUYER = "buyer", "Buyer"
        BOTH = "both", "Supplier and buyer"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending review"
        REVIEWING = "reviewing", "Under review"
        VERIFIED = "verified", "Verified by ETG review"
        REJECTED = "rejected", "Not approved"
        SUSPENDED = "suspended", "Suspended"

    contact_name = models.CharField(max_length=120)
    contact_email = models.EmailField()
    organisation_name = models.CharField(max_length=160)
    country = models.CharField(max_length=80)
    party_type = models.CharField(max_length=12, choices=PartyType.choices)
    sector = models.CharField(max_length=120)
    website_url = models.URLField(blank=True)
    public_description = models.CharField(max_length=360)
    verification_status = models.CharField(max_length=16, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    is_public = models.BooleanField(default=False)
    private_review_note = models.TextField(max_length=2000, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_trade_parties")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("organisation_name",)
        indexes = [models.Index(fields=("verification_status", "is_public"), name="trade_party_public_idx")]

    def save(self, *args, **kwargs):
        from django.utils import timezone
        if self.verification_status != self.VerificationStatus.VERIFIED:
            self.is_public = False
            self.verified_at = None
        elif self.verified_at is None:
            self.verified_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.organisation_name} ({self.get_party_type_display()})"


class TradeComplianceReview(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        REVIEWING = "reviewing", "Under review"
        ACTION_REQUIRED = "action_required", "Further checks required"
        CLEARED = "cleared", "Internal review cleared"
        REJECTED = "rejected", "Not cleared"

    opportunity = models.ForeignKey(TradeOpportunity, on_delete=models.CASCADE, related_name="compliance_reviews")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NOT_STARTED)
    origin_country_checks = models.CharField(max_length=500, blank=True)
    destination_country_checks = models.CharField(max_length=500, blank=True)
    document_checklist = models.TextField(max_length=2000, blank=True)
    internal_notes = models.TextField(max_length=3000, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="trade_compliance_reviews")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)

    def __str__(self):
        return f"Internal compliance review: {self.opportunity.title}"


class TradeEvidenceRecord(models.Model):
    class DocumentType(models.TextChoices):
        BUSINESS_REGISTRATION = "business_registration", "Business registration"
        TAX = "tax", "Tax or revenue document"
        CERTIFICATE_OF_ORIGIN = "certificate_of_origin", "Certificate of origin"
        COMMERCIAL_INVOICE = "commercial_invoice", "Commercial invoice"
        PACKING_LIST = "packing_list", "Packing list"
        QUALITY_CERTIFICATE = "quality_certificate", "Quality or inspection certificate"
        EXPORT_PERMIT = "export_permit", "Export permit"
        IMPORT_PERMIT = "import_permit", "Import permit"
        CONTRACT = "contract", "Contract or purchase order"
        OTHER = "other", "Other supporting evidence"

    class ReviewStatus(models.TextChoices):
        PENDING = "pending", "Pending review"
        ACCEPTED = "accepted", "Accepted for internal file"
        REJECTED = "rejected", "Rejected or unreadable"
        REPLACEMENT = "replacement", "Replacement requested"

    class ScanStatus(models.TextChoices):
        NOT_SCANNED = "not_scanned", "Not scanned"
        QUEUED = "queued", "Queued for malware scan"
        SCANNING = "scanning", "Malware scan in progress"
        CLEAN = "clean", "Scanner reported clean"
        INFECTED = "infected", "Malware detected"
        ERROR = "error", "Scanner error"

    compliance_review = models.ForeignKey(
        TradeComplianceReview, on_delete=models.CASCADE, related_name="evidence_records"
    )
    document_type = models.CharField(max_length=32, choices=DocumentType.choices)
    title = models.CharField(max_length=180)
    issuing_country = models.CharField(max_length=80, blank=True)
    reference_number = models.CharField(max_length=120, blank=True)
    storage_backend = models.CharField(max_length=40, blank=True, help_text="Configured private object-storage alias; never a public URL.")
    private_object_key = models.CharField(max_length=500, blank=True, help_text="Private object key only; never a public URL or filesystem path.")
    sha256_checksum = models.CharField(max_length=64, blank=True)
    content_type = models.CharField(max_length=120, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    retention_until = models.DateField(null=True, blank=True, db_index=True)
    legal_hold = models.BooleanField(default=False)
    legal_hold_reason = models.CharField(max_length=500, blank=True)
    legal_hold_set_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="trade_evidence_legal_holds")
    legal_hold_set_at = models.DateTimeField(null=True, blank=True)
    storage_deletion_status = models.CharField(max_length=16, choices=(("active", "Active"), ("deleted", "Deleted"), ("failed", "Deletion failed")), default="active")
    storage_deleted_at = models.DateTimeField(null=True, blank=True)
    review_status = models.CharField(max_length=16, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    scan_status = models.CharField(max_length=16, choices=ScanStatus.choices, default=ScanStatus.NOT_SCANNED)
    scanner_name = models.CharField(max_length=80, blank=True)
    scan_reference = models.CharField(max_length=160, blank=True)
    scanned_at = models.DateTimeField(null=True, blank=True)
    scan_started_at = models.DateTimeField(null=True, blank=True)
    private_review_note = models.TextField(max_length=2000, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="recorded_trade_evidence")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_trade_evidence")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("compliance_review", "review_status"), name="trade_evidence_status_idx")]

    def save(self, *args, **kwargs):
        from datetime import timedelta
        from django.conf import settings
        from django.utils import timezone
        if self.retention_until is None and self._state.adding:
            retention_days = max(1, int(getattr(settings, "ETG_TRADE_EVIDENCE_RETENTION_DAYS", 3650)))
            self.retention_until = timezone.localdate() + timedelta(days=retention_days)
        if self.legal_hold and (not self.legal_hold_reason.strip() or not self.legal_hold_set_by_id or not self.legal_hold_set_at):
            raise ValidationError("A legal hold requires a reason, responsible staff member and timestamp.")
        super().save(*args, **kwargs)

    def clean(self):
        from django.core.exceptions import ValidationError
        import re
        if self.sha256_checksum and not re.fullmatch(r"[a-fA-F0-9]{64}", self.sha256_checksum):
            raise ValidationError({"sha256_checksum": "Enter a valid SHA-256 checksum."})
        if self.private_object_key and (
            self.private_object_key.startswith(("/", "\\\\")) or
            "://" in self.private_object_key or
            any(part == ".." for part in self.private_object_key.split("/"))
        ):
            raise ValidationError({"private_object_key": "Use a private object key, not a URL or filesystem traversal path."})
        if self.content_type and len(self.content_type) > 120:
            raise ValidationError({"content_type": "Content type is too long."})
        if self.review_status == self.ReviewStatus.ACCEPTED and self.scan_status != self.ScanStatus.CLEAN:
            raise ValidationError({"review_status": "Evidence cannot be accepted until the trusted malware scanner reports clean."})

    def __str__(self):
        return f"{self.title} — {self.compliance_review.opportunity.title}"



class TradeEvidenceScanEvent(models.Model):
    class Outcome(models.TextChoices):
        CLEAN = "clean", "Scanner reported clean"
        INFECTED = "infected", "Malware detected"
        ERROR = "error", "Scanner error"

    """Append-only record of a trusted malware scanner result."""
    evidence = models.ForeignKey(
        TradeEvidenceRecord, on_delete=models.PROTECT, related_name="scan_events"
    )
    scanner_name = models.CharField(max_length=80)
    scan_reference = models.CharField(max_length=160)
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    completed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-completed_at", "-pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Trade evidence scan events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Trade evidence scan events cannot be deleted.")

    def __str__(self):
        return f"{self.evidence_id}: {self.scanner_name} — {self.outcome}"


class TradeEvidenceAccessEvent(models.Model):
    """Append-only audit record for a staff-initiated approved-document retrieval."""
    evidence = models.ForeignKey(
        TradeEvidenceRecord, on_delete=models.PROTECT, related_name="access_events"
    )
    accessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="trade_evidence_access_events",
    )
    storage_key = models.CharField(max_length=500)
    delivery_method = models.CharField(max_length=32, default="authenticated_stream")
    accessed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-accessed_at", "-pk")
        indexes = [
            models.Index(fields=("evidence", "accessed_at"), name="trade_evidence_access_idx")
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Trade evidence access events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Trade evidence access events cannot be deleted.")

    def __str__(self):
        return f"{self.evidence_id} accessed by {self.accessed_by_id} at {self.accessed_at}"



class TradeEvidenceDeletionEvent(models.Model):
    class Action(models.TextChoices):
        REQUESTED = "requested", "Deletion authorised and requested"
        DELETED = "deleted", "Private object deleted"
        FAILED = "failed", "Deletion failed"

    """Append-only evidence of authorised private-object deletion attempts."""
    evidence = models.ForeignKey(TradeEvidenceRecord, on_delete=models.PROTECT, related_name="deletion_events")
    action = models.CharField(max_length=16, choices=Action.choices)
    object_key = models.CharField(max_length=500)
    sha256_checksum = models.CharField(max_length=64, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approved_trade_evidence_deletions")
    reason = models.CharField(max_length=500)
    detail = models.CharField(max_length=500, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-occurred_at", "-pk")
        indexes = [models.Index(fields=("evidence", "occurred_at"), name="trade_evidence_delete_idx")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Trade evidence deletion events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Trade evidence deletion events cannot be deleted.")

    def __str__(self):
        return f"{self.evidence_id}: {self.action} by {self.approved_by_id}"


class TradeEvidenceDeletionApproval(models.Model):
    """Superuser-approved, single-use authorisation for one evidence deletion."""
    evidence = models.ForeignKey(TradeEvidenceRecord, on_delete=models.PROTECT, related_name="deletion_approvals")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="trade_evidence_deletion_approvals")
    reason = models.CharField(max_length=500)
    approved_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-approved_at", "-pk")

    def save(self, *args, **kwargs):
        if not self.pk:
            if not self.approved_by_id or not self.approved_by.is_superuser or not self.reason.strip():
                raise ValidationError("Deletion approval requires a superuser and a documented reason.")
        else:
            previous = type(self).objects.get(pk=self.pk)
            if previous.used_at is not None or self.used_at is None or set(kwargs.get("update_fields") or ()) != {"used_at"}:
                raise ValidationError("Deletion approvals are immutable and may only be consumed once.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Deletion approvals cannot be deleted.")

    def __str__(self):
        return f"Approval {self.pk} for evidence {self.evidence_id}"


class GeneralMediaAsset(models.Model):
    """Private, non-trade media quarantine record; clean scan is not publication approval."""

    class AssetType(models.TextChoices):
        AD_BANNER = "ad_banner", "Advertising banner"
        AD_VIDEO = "ad_video", "Advertising video"
        AD_THUMBNAIL = "ad_thumbnail", "Advertising thumbnail"
        SPONSOR_LOGO = "sponsor_logo", "Sponsorship logo"
        PRODUCT_IMAGE = "product_image", "Product image"
        PROFILE_IMAGE = "profile_image", "Profile image"
        SELLER_EVIDENCE = "seller_evidence", "Private seller case evidence"
        OTHER = "other", "Other approved media"

    class ProcessingStatus(models.TextChoices):
        QUARANTINED = "quarantined", "Private quarantine"
        QUEUED = "queued", "Waiting for malware scan"
        SCANNING = "scanning", "Malware scan in progress"
        CLEAN = "clean", "Scan clean; awaiting moderation"
        INFECTED = "infected", "Malware detected"
        ERROR = "error", "Scan failed or unavailable"
        RELEASED = "released", "Released by an authorised workflow"
        REJECTED = "rejected", "Rejected"

    class ModerationStatus(models.TextChoices):
        PENDING = "pending", "Pending moderation"
        APPROVED = "approved", "Approved for release"
        REJECTED = "rejected", "Rejected by moderation"

    asset_type = models.CharField(max_length=32, choices=AssetType.choices)
    storage_backend = models.CharField(max_length=40)
    private_object_key = models.CharField(max_length=500)
    sha256_checksum = models.CharField(max_length=64)
    content_type = models.CharField(max_length=120)
    file_size_bytes = models.PositiveBigIntegerField()
    processing_status = models.CharField(max_length=16, choices=ProcessingStatus.choices, default=ProcessingStatus.QUARANTINED)
    moderation_status = models.CharField(max_length=16, choices=ModerationStatus.choices, default=ModerationStatus.PENDING)
    scanner_name = models.CharField(max_length=80, blank=True)
    scan_reference = models.CharField(max_length=160, blank=True)
    scanned_at = models.DateTimeField(null=True, blank=True)
    scan_started_at = models.DateTimeField(null=True, blank=True)
    scan_attempts = models.PositiveSmallIntegerField(default=0)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="etg_media_assets")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_etg_media_assets")
    parent_type = models.CharField(max_length=64, blank=True)
    parent_id = models.PositiveBigIntegerField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)

    moderation_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="reviewed_etg_media_assets",
    )
    moderation_reviewed_at = models.DateTimeField(null=True, blank=True)
    moderation_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("processing_status", "created_at"), name="media_asset_queue_idx"),
            models.Index(fields=("owner", "created_at"), name="media_asset_owner_idx"),
        ]

    def clean(self):
        import re
        if not re.fullmatch(r"[a-fA-F0-9]{64}", self.sha256_checksum or ""):
            raise ValidationError({"sha256_checksum": "A valid SHA-256 checksum is required."})
        if self.file_size_bytes is None or self.file_size_bytes < 1:
            raise ValidationError({"file_size_bytes": "Media assets must contain at least one byte."})
        key = self.private_object_key or ""
        if (
            not key.startswith("media-quarantine/")
            or key.startswith(("/", "\\\\"))
            or "://" in key
            or any(part in {"", ".", ".."} for part in key.split("/"))
        ):
            raise ValidationError({"private_object_key": "Use a generated key inside the private media-quarantine prefix."})
        if self.moderation_status == self.ModerationStatus.APPROVED and self.processing_status not in {
            self.ProcessingStatus.CLEAN, self.ProcessingStatus.RELEASED,
        }:
            raise ValidationError({"moderation_status": "Media cannot be approved before a clean malware scan."})
        if self.processing_status == self.ProcessingStatus.RELEASED and (
            self.moderation_status != self.ModerationStatus.APPROVED
            or not self.scanned_at
            or not self.released_at
        ):
            raise ValidationError({"processing_status": "Release requires a clean scan, moderation approval and release timestamp."})

    def __str__(self):
        return f"{self.asset_type}: {self.processing_status} ({self.pk or 'unsaved'})"


class GeneralMediaScanEvent(models.Model):
    """Append-only, content-minimised record of a trusted general-media scan."""

    class Outcome(models.TextChoices):
        CLEAN = "clean", "Scanner reported clean"
        INFECTED = "infected", "Malware detected"
        ERROR = "error", "Scanner error"

    asset = models.ForeignKey(GeneralMediaAsset, on_delete=models.PROTECT, related_name="scan_events")
    scanner_name = models.CharField(max_length=80)
    scan_reference = models.CharField(max_length=160)
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    sha256_checksum = models.CharField(max_length=64)
    file_size_bytes = models.PositiveBigIntegerField()
    completed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-completed_at", "-pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("General media scan events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("General media scan events cannot be deleted.")

    def __str__(self):
        return f"{self.asset_id}: {self.scanner_name} — {self.outcome}"


class GeneralMediaModerationEvent(models.Model):
    """Append-only audit of general-media moderation and release decisions."""

    class Action(models.TextChoices):
        APPROVED = "approved", "Approved for release"
        REJECTED = "rejected", "Rejected"
        RELEASED = "released", "Released from quarantine"

    asset = models.ForeignKey(GeneralMediaAsset, on_delete=models.PROTECT, related_name="moderation_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_media_moderation_events")
    action = models.CharField(max_length=16, choices=Action.choices)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("General media moderation events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("General media moderation events cannot be deleted.")


class GeneralMediaAccessEvent(models.Model):
    """Append-only audit of authenticated retrieval from released media storage."""
    asset = models.ForeignKey(
        GeneralMediaAsset, on_delete=models.PROTECT, related_name="access_events",
    )
    accessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="general_media_access_events",
    )
    delivery_method = models.CharField(max_length=32, default="authenticated_stream")
    accessed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-accessed_at", "-pk")
        indexes = [
            models.Index(fields=("asset", "accessed_at"), name="general_media_access_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("General media access events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("General media access events cannot be deleted.")

    def __str__(self):
        return f"Media {self.asset_id} accessed by {self.accessed_by_id}"


class GeneralMediaPublicAccessEvent(models.Model):
    """Append-only, anonymous-safe audit of public advertising media delivery."""
    asset = models.ForeignKey(
        GeneralMediaAsset, on_delete=models.PROTECT,
        related_name="public_access_events",
    )
    creative_type = models.CharField(max_length=24)
    creative_id = models.PositiveBigIntegerField()
    slot = models.CharField(max_length=24)
    delivered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-delivered_at", "-pk")
        indexes = [
            models.Index(
                fields=("asset", "delivered_at"),
                name="general_media_public_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("General media public access events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("General media public access events cannot be deleted.")


class ETGWorkerHeartbeat(models.Model):
    """Minimal operational heartbeat; deliberately stores no hostnames or secrets."""

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        STOPPING = "stopping", "Stopping"
        STOPPED = "stopped", "Stopped"
        ERROR = "error", "Error"

    worker_name = models.SlugField(max_length=80)
    instance_id = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RUNNING)
    started_at = models.DateTimeField()
    last_seen_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("worker_name", "-last_seen_at")
        constraints = [
            models.UniqueConstraint(fields=("worker_name", "instance_id"), name="etg_worker_instance_uniq"),
        ]
        indexes = [
            models.Index(fields=("worker_name", "last_seen_at"), name="etg_worker_seen_idx"),
        ]

    def __str__(self):
        return f"{self.worker_name}: {self.status}"


class ETGOperationalIncident(models.Model):
    """Mutable current incident state; every state transition is separately audited."""

    class Severity(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        RESOLVED = "resolved", "Resolved"

    title = models.CharField(max_length=160)
    summary = models.CharField(max_length=1000)
    source = models.SlugField(max_length=80)
    source_key = models.CharField(max_length=64, unique=True, null=True, blank=True)
    severity = models.CharField(max_length=12, choices=Severity.choices, default=Severity.MEDIUM)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_incidents_created",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="etg_incidents_assigned",
    )
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="etg_incidents_acknowledged",
    )
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="etg_incidents_resolved",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("status", "severity", "created_at"), name="etg_incident_queue_idx"),
        ]

    def __str__(self):
        return f"{self.get_severity_display()}: {self.title}"


class ETGOperationalIncidentEvent(models.Model):
    """Append-only audit history for incident creation, assignment and resolution."""

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        ASSIGNED = "assigned", "Assigned"
        RESOLVED = "resolved", "Resolved"
        REOPENED = "reopened", "Reopened"

    incident = models.ForeignKey(
        ETGOperationalIncident, on_delete=models.PROTECT, related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="etg_operational_incident_events",
    )
    action = models.CharField(max_length=16, choices=Action.choices)
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Operational incident events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Operational incident events cannot be deleted.")


# Keep governed integration request models in Django's model registry.
from .request_models import IntegrationRequest, IntegrationRequestEvent, IntegrationRequestReview, IntegrationReleaseGate, IntegrationReleaseGateEvent  # noqa: E402,F401


class IntegrationHealthEvent(models.Model):
    class Outcome(models.TextChoices):
        SUCCESS = "success", "Successful check"
        FAILURE = "failure", "Failed check"

    class Source(models.TextChoices):
        ADAPTER = "adapter", "Provider adapter"
        MANUAL = "manual", "Authorised manual check"

    connection = models.ForeignKey(IntegrationConnection, on_delete=models.PROTECT, related_name="health_events")
    outcome = models.CharField(max_length=12, choices=Outcome.choices)
    source = models.CharField(max_length=12, choices=Source.choices)
    error_code = models.CharField(max_length=48, blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="integration_health_checks")
    checked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-checked_at", "-pk")
        indexes = [models.Index(fields=("connection", "checked_at"), name="int_health_conn_date_idx")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Integration health events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Integration health events cannot be deleted.")
