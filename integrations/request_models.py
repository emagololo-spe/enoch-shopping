"""Database models for governed ETG integration requests."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class IntegrationRequest(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        IN_REVIEW = "in_review", "In review"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        RECOMMENDED = "recommended", "Recommended for Group Owner decision"
        APPROVED = "approved", "Approved (not activated)"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    product_slug = models.SlugField(max_length=80, db_index=True)
    capability_name = models.CharField(max_length=120)
    purpose = models.CharField(max_length=1000)
    provider_name = models.CharField(max_length=160)
    documentation_url = models.URLField(blank=True)
    data_classification = models.CharField(max_length=20)
    requested_scopes = models.JSONField(default=list, blank=True)
    risk_flags = models.JSONField(default=list, blank=True)
    data_fields = models.CharField(max_length=1500)
    auth_summary = models.CharField(max_length=1500)
    audit_summary = models.CharField(max_length=1500)
    failure_summary = models.CharField(max_length=1500)
    test_evidence_summary = models.CharField(max_length=1500)
    requires_security_review = models.BooleanField(default=False)
    requires_finance_compliance_review = models.BooleanField(default=False)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_integration_requests")
    assigned_reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="assigned_etg_integration_reviews")
    decision_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="decided_etg_integration_requests")
    decision_note = models.CharField(max_length=1000, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-submitted_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("product_slug", "capability_name"), condition=~models.Q(status="rejected") & ~models.Q(status="withdrawn"), name="etg_active_capability_request_uniq"),
        ]
        indexes = [models.Index(fields=("status", "submitted_at"), name="etg_int_req_status_idx")]

    def __str__(self):
        return f"{self.product_slug}: {self.capability_name} ({self.status})"


class IntegrationRequestEvent(models.Model):
    request = models.ForeignKey(IntegrationRequest, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="etg_integration_request_events")
    action = models.CharField(max_length=32)
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Integration request events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Integration request events cannot be deleted.")

    def __str__(self):
        return f"{self.request_id}: {self.action}"


class IntegrationRequestReview(models.Model):
    """Independent, scoped security or Finance review of an integration request."""
    class ReviewType(models.TextChoices):
        SECURITY = "security", "Security review"
        FINANCE_COMPLIANCE = "finance_compliance", "Finance and compliance review"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        REJECTED = "rejected", "Rejected"

    request = models.ForeignKey(IntegrationRequest, on_delete=models.PROTECT, related_name="reviews")
    review_type = models.CharField(max_length=24, choices=ReviewType.choices)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_integration_reviews")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_integration_review_assignments")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    note = models.CharField(max_length=1500, blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("review_type", "pk")
        constraints = [
            models.UniqueConstraint(fields=("request", "review_type"), name="etg_req_review_type_uniq"),
        ]
        indexes = [models.Index(fields=("reviewer", "status"), name="etg_req_reviewer_status_idx")]

    def __str__(self):
        return f"{self.request_id}: {self.review_type} ({self.status})"


class IntegrationReleaseGate(models.Model):
    """Evidence-backed pre-staging checklist; never enables production traffic."""
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY_FOR_STAGING = "ready_for_staging", "Ready for isolated staging"
        BLOCKED = "blocked", "Blocked"

    request = models.OneToOneField(IntegrationRequest, on_delete=models.PROTECT, related_name="release_gate")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    sandbox_tested = models.BooleanField(default=False)
    contract_tests_passed = models.BooleanField(default=False)
    credentials_in_secret_manager = models.BooleanField(default=False)
    callback_authentication_verified = models.BooleanField(default=False)
    replay_protection_verified = models.BooleanField(default=False)
    least_privilege_verified = models.BooleanField(default=False)
    privacy_review_completed = models.BooleanField(default=False)
    monitoring_and_alerts_configured = models.BooleanField(default=False)
    rollback_plan_tested = models.BooleanField(default=False)
    reconciliation_plan_verified = models.BooleanField(default=False)
    evidence_summary = models.CharField(max_length=2000, blank=True)
    evidence_url = models.URLField(blank=True)
    assessed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_integration_release_assessments")
    assessed_at = models.DateTimeField(auto_now=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-assessed_at", "-pk")

    def __str__(self):
        return f"{self.request_id}: {self.status}"


class IntegrationReleaseGateEvent(models.Model):
    gate = models.ForeignKey(IntegrationReleaseGate, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_integration_release_events")
    action = models.CharField(max_length=32)
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Integration release gate events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Integration release gate events cannot be deleted.")
