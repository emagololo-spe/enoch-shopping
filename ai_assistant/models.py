import uuid

from django.conf import settings
from django.db import models


class Conversation(models.Model):
    class Division(models.TextChoices):
        GENERAL = "general", "ETG General"
        BUSINESS_OS = "business_os", "Business OS"
        MARKETPLACE = "marketplace", "Enock Shopping Center"
        FINANCE = "finance", "Finance and Commission Exchange"
        AI = "ai", "AI and Automation"
        EDUCATION = "education", "Education and Digital Learning"
        ADVERTISING = "advertising", "Advertising and Marketing"
        MEDIA = "media", "ETG TV, Music and Entertainment"
        LOGISTICS = "logistics", "Logistics and Transport"
        INTERNET = "internet", "Internet and Infrastructure"
        HARDWARE = "hardware", "Hardware and Innovation"
        TRADE = "trade", "International Trade and Partnerships"
        HEALTH_AGRI_ENERGY = "health_agri_energy", "HealthTech, Agriculture and Energy"
        CYBERSECURITY = "cybersecurity", "Cybersecurity and Digital Trust"
        FUTURELAB = "futurelab", "Research and FutureLab"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="etg_ai_conversations")
    division = models.CharField(max_length=32, choices=Division.choices, default=Division.GENERAL, db_index=True)
    title = models.CharField(max_length=120, default="New conversation")
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at", "-pk")
        indexes = [models.Index(fields=("owner", "is_archived", "-updated_at"), name="etg_ai_owner_recent")]

    def __str__(self):
        return f"{self.title} ({self.owner_id})"


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=Role.choices)
    content = models.TextField(max_length=8000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [models.Index(fields=("conversation", "created_at"), name="etg_ai_msg_time")]

    def __str__(self):
        return f"{self.role} message #{self.pk}"


class AIProviderConfig(models.Model):
    class Status(models.TextChoices):
        NOT_CONFIGURED = "not_configured", "Not configured"
        CREDENTIALS_PENDING = "credentials_pending", "Credentials pending"
        READY_FOR_ADAPTER = "ready_for_adapter", "Ready for adapter"

    name = models.CharField(max_length=80, default="ETG AI provider")
    model_name = models.CharField(max_length=120, blank=True)
    api_base_url = models.URLField(blank=True)
    credential_reference = models.CharField(max_length=120, blank=True, help_text="Environment variable or secrets-manager key name only. Never enter the secret value.")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.NOT_CONFIGURED)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="etg_ai_provider_updates")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name



AI_DATA_CONSENT_VERSION = "2026-12-26-v1"


class AIDataConsent(models.Model):
    """Per-user, revocable permission to send conversation content to the configured AI provider."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="etg_ai_data_consent",
    )
    consent_version = models.CharField(max_length=32)
    granted_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_current(self):
        return (
            self.consent_version == AI_DATA_CONSENT_VERSION
            and self.revoked_at is None
        )

    def __str__(self):
        return f"AI data consent for user {self.user_id}"


class AgentGatewayAuditEvent(models.Model):
    """Minimal audit metadata for ETG agent-gateway requests; never stores user query text."""

    class Outcome(models.TextChoices):
        SUCCESS = "success", "Success"
        REJECTED = "rejected", "Rejected"
        ERROR = "error", "Error"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="etg_agent_gateway_events",
    )
    request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    action = models.CharField(max_length=80)
    outcome = models.CharField(max_length=12, choices=Outcome.choices)
    response_status = models.PositiveSmallIntegerField()
    result_count = models.PositiveSmallIntegerField(default=0)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-occurred_at", "-pk")
        indexes = [
            models.Index(fields=("actor", "-occurred_at"), name="etg_agent_actor_time"),
            models.Index(fields=("action", "-occurred_at"), name="etg_agent_action_time"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Agent gateway audit events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Agent gateway audit events cannot be deleted through the application.")

    def __str__(self):
        return f"{self.action} {self.outcome} ({self.request_id})"
