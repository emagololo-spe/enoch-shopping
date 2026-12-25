from django.db import models

class Country(models.Model):
    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=100)
    currency = models.CharField(max_length=10, default="USD")
    language = models.CharField(max_length=20, default="en")
    active = models.BooleanField(default=True)
    tax_rate = models.DecimalField(max_digits=6, decimal_places=3, default=0)

class CurrencyRate(models.Model):
    base = models.CharField(max_length=10)
    quote = models.CharField(max_length=10)
    rate = models.DecimalField(max_digits=20, decimal_places=8)
    updated_at = models.DateTimeField(auto_now=True)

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
