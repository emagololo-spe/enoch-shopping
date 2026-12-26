from django.conf import settings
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
