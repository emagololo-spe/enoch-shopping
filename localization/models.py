from django.db import models
from django.utils import timezone

class Country(models.Model):
    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=100)
    currency = models.CharField(max_length=10, default="USD")
    language = models.CharField(max_length=20, default="en")
    active = models.BooleanField(default=True)
    tax_rate = models.DecimalField(max_digits=6, decimal_places=3, default=0)

class CurrencyRate(models.Model):
    """Configured FX quote with provenance and an explicit validity window."""

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual entry"
        CENTRAL_BANK = "central_bank", "Central bank"
        PROVIDER = "provider", "Exchange-rate provider"
        PARTNER = "partner", "Financial partner"
        IMPORTED = "imported", "Imported feed"

    base = models.CharField(max_length=10)
    quote = models.CharField(max_length=10)
    rate = models.DecimalField(max_digits=20, decimal_places=8)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    source_reference = models.CharField(max_length=240, blank=True)
    effective_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["base", "quote", "-effective_at", "-updated_at"]
        indexes = [
            models.Index(fields=["base", "quote", "is_active", "effective_at"],
                         name="etg_fx_pair_active_time_idx"),
        ]

    def clean(self):
        errors = {}
        for field in ("base", "quote"):
            value = (getattr(self, field) or "").upper()
            if len(value) != 3 or not value.isalpha():
                errors[field] = "Use a three-letter alphabetic currency code."
            else:
                setattr(self, field, value)
        if self.base and self.quote and self.base == self.quote:
            errors["quote"] = "Base and quote currencies must be different."
        if self.rate is None or not self.rate.is_finite() or self.rate <= 0:
            errors["rate"] = "Exchange rate must be a positive finite number."
        if self.expires_at and self.effective_at and self.expires_at <= self.effective_at:
            errors["expires_at"] = "Expiry must be later than the effective timestamp."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.base}/{self.quote} — {self.rate}"

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone


class CountryMarketProfile(models.Model):
    """Operational readiness record; a country is not live until launch gates pass."""
    class Stage(models.TextChoices):
        PLANNED = "planned", "Planned"
        PILOT = "pilot", "Pilot"
        LIVE = "live", "Live"
        SUSPENDED = "suspended", "Suspended"

    class Gate(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_REVIEW = "in_review", "In review"
        VERIFIED = "verified", "Verified"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    country = models.OneToOneField(Country, on_delete=models.PROTECT, related_name="market_profile")
    stage = models.CharField(max_length=12, choices=Stage.choices, default=Stage.PLANNED)
    supported_languages = models.JSONField(default=list, blank=True)
    supported_currencies = models.JSONField(default=list, blank=True)
    payment_methods = models.JSONField(default=list, blank=True)
    shipping_methods = models.JSONField(default=list, blank=True)
    legal_status = models.CharField(max_length=16, choices=Gate.choices, default=Gate.NOT_STARTED)
    privacy_status = models.CharField(max_length=16, choices=Gate.choices, default=Gate.NOT_STARTED)
    tax_status = models.CharField(max_length=16, choices=Gate.choices, default=Gate.NOT_STARTED)
    payments_status = models.CharField(max_length=16, choices=Gate.choices, default=Gate.NOT_STARTED)
    logistics_status = models.CharField(max_length=16, choices=Gate.choices, default=Gate.NOT_STARTED)
    support_status = models.CharField(max_length=16, choices=Gate.choices, default=Gate.NOT_STARTED)
    terms_url = models.URLField(blank=True)
    privacy_notice_url = models.URLField(blank=True)
    support_email = models.EmailField(blank=True)
    support_phone = models.CharField(max_length=40, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="reviewed_etg_markets")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    internal_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    REQUIRED_LAUNCH_GATES = ("legal_status", "privacy_status", "tax_status",
                             "payments_status", "support_status")

    class Meta:
        ordering = ["country__name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(stage__in=["planned", "pilot", "live", "suspended"]),
                name="etg_market_valid_stage",
            ),
        ]

    def clean(self):
        errors = {}
        for field in ("supported_languages", "supported_currencies", "payment_methods", "shipping_methods"):
            value = getattr(self, field)
            if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
                errors[field] = "Provide a list of non-empty text values."
        if self.stage == self.Stage.LIVE:
            if not self.country.active:
                errors["stage"] = "A live market must have an active country record."
            for field in self.REQUIRED_LAUNCH_GATES:
                if getattr(self, field) != self.Gate.VERIFIED:
                    errors[field] = "This gate must be verified before the market can go live."
            if self.logistics_status not in {self.Gate.VERIFIED, self.Gate.NOT_APPLICABLE}:
                errors["logistics_status"] = "Verify logistics or mark it not applicable for this market."
            if not self.terms_url or not self.privacy_notice_url:
                errors["terms_url"] = "Public terms and privacy notice URLs are required for a live market."
            if not self.support_email and not self.support_phone:
                errors["support_email"] = "Provide a customer support email or phone number."
            if not self.supported_languages or not self.supported_currencies or not self.payment_methods:
                errors["supported_languages"] = "A live market needs configured languages, currencies and payment methods."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.country.name} — {self.get_stage_display()}"


class TaxRule(models.Model):
    """Evidence-backed, effective-dated tax rule; not automatically applied at checkout."""
    class TaxType(models.TextChoices):
        VAT = "vat", "Value-added tax"
        GST = "gst", "Goods and services tax"
        SALES = "sales", "Sales tax"
        EXCISE = "excise", "Excise"
        WITHHOLDING = "withholding", "Withholding"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        RETIRED = "retired", "Retired"

    country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name="tax_rules")
    code = models.CharField(max_length=48)
    name = models.CharField(max_length=160)
    tax_type = models.CharField(max_length=16, choices=TaxType.choices)
    rate = models.DecimalField(max_digits=7, decimal_places=4)
    is_inclusive = models.BooleanField(default=False)
    applies_to_shipping = models.BooleanField(default=False)
    effective_from = models.DateField()
    effective_until = models.DateField(null=True, blank=True)
    source_reference = models.CharField(max_length=240)
    evidence_reference = models.CharField(max_length=240)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="created_etg_tax_rules")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="approved_etg_tax_rules")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["country__name", "code", "-effective_from"]
        constraints = [
            models.UniqueConstraint(fields=["country", "code", "effective_from"], name="etg_tax_country_code_start_uniq"),
            models.CheckConstraint(condition=Q(rate__gte=0) & Q(rate__lte=100), name="etg_tax_rate_0_100"),
            models.CheckConstraint(condition=Q(effective_until__isnull=True) | Q(effective_until__gte=models.F("effective_from")), name="etg_tax_valid_period"),
        ]
        indexes = [models.Index(fields=["country", "status", "effective_from"], name="etg_tax_country_status_idx")]

    def clean(self):
        errors = {}
        if self.rate is None or self.rate < 0 or self.rate > 100:
            errors["rate"] = "Tax rate must be between 0 and 100 percent."
        if self.effective_until and self.effective_until < self.effective_from:
            errors["effective_until"] = "End date cannot be earlier than start date."
        if not self.source_reference.strip() or not self.evidence_reference.strip():
            errors["evidence_reference"] = "A legal source and supporting evidence reference are required."
        if self.status == self.Status.APPROVED:
            if not self.approved_by_id or not self.approved_at:
                errors["approved_by"] = "Approved rules require reviewer and approval timestamp."
            if self.approved_by_id == self.created_by_id:
                errors["approved_by"] = "The rule creator cannot approve their own tax rule."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = TaxRule.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if previous == self.Status.APPROVED:
                raise ValidationError("Approved tax rules are immutable; create a new effective-dated rule.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Tax rules cannot be deleted; retire or supersede them.")

    def __str__(self):
        return f"{self.country.code} — {self.code} ({self.rate}%)"
