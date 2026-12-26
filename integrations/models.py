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
