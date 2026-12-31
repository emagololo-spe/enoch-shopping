from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        SELLER = "seller", "Seller"
        ADMIN = "admin", "Admin"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    phone = models.CharField(max_length=30, blank=True)
    country = models.CharField(max_length=80, default="Uganda")
    currency = models.CharField(max_length=10, default="UGX")
    email_verified = models.BooleanField(default=False)
    phone_verified = models.BooleanField(default=False)

    def __str__(self):
        return self.username


class CustomerVerificationCredential(models.Model):
    """Revocable QR credential; only a hash of the bearer token is persisted."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="verification_credentials")
    token_hash = models.CharField(max_length=64, unique=True)
    token_hint = models.CharField(max_length=8)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_active(self):
        from django.utils import timezone
        return self.revoked_at is None and self.expires_at > timezone.now()


class OneTimeCode(models.Model):
    class Purpose(models.TextChoices):
        VERIFY_EMAIL = "verify_email", "Verify email"
        VERIFY_PHONE = "verify_phone", "Verify phone"
        SENSITIVE_ACTION = "sensitive_action", "Sensitive action"

    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="one_time_codes")
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    destination = models.CharField(max_length=254)
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]


class CustomerDataRightsRequest(models.Model):
    class RequestType(models.TextChoices):
        ACCESS = "access", "Access my personal data"
        PORTABILITY = "portability", "Receive a portable copy of my data"
        CORRECTION = "correction", "Correct inaccurate data"
        DELETION = "deletion", "Request account/data deletion"
        RESTRICTION = "restriction", "Restrict or object to a use of my data"
        PRIVACY_CONCERN = "privacy_concern", "Report a privacy concern"

    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        REVIEWING = "reviewing", "Under review"
        NEEDS_INFORMATION = "needs_information", "More information required"
        APPROVED = "approved", "Approved for controlled processing"
        REJECTED = "rejected", "Not approved"
        COMPLETED = "completed", "Completed"
        WITHDRAWN = "withdrawn", "Withdrawn by customer"

    requester = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="data_rights_requests"
    )
    request_type = models.CharField(max_length=20, choices=RequestType.choices)
    description = models.TextField(max_length=3000)
    affected_data = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED)
    staff_note = models.TextField(max_length=3000, blank=True)
    assigned_to = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assigned_data_rights_requests",
    )
    received_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-received_at",)
        indexes = [
            models.Index(fields=("status", "received_at"), name="data_rights_status_idx"),
            models.Index(fields=("requester", "received_at"), name="data_rights_user_idx"),
        ]

    def __str__(self):
        return f"Privacy request #{self.pk} — {self.get_request_type_display()}"


class CustomerDataRightsEvent(models.Model):
    """Append-only audit history for customer privacy-rights requests."""
    request = models.ForeignKey(
        CustomerDataRightsRequest, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="data_rights_actions"
    )
    previous_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, choices=CustomerDataRightsRequest.Status.choices)
    note = models.CharField(max_length=1000, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        if self.pk:
            raise ValidationError("Customer data-rights events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("Customer data-rights events cannot be deleted.")

    def __str__(self):
        return f"Request #{self.request_id}: {self.previous_status or 'created'} → {self.new_status}"


class ETGAccountProfile(models.Model):
    """Group-level profile kept separate from marketplace customer/seller records."""
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="etg_account_profile"
    )
    display_name = models.CharField(max_length=120, blank=True)
    job_title = models.CharField(max_length=120, blank=True)
    division = models.CharField(max_length=80, blank=True)
    bio = models.CharField(max_length=500, blank=True)
    preferred_language = models.CharField(max_length=20, default="en")
    timezone = models.CharField(max_length=64, default="Africa/Kampala")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.display_name or self.user.get_full_name() or self.user.username


class ETGStaffInvitation(models.Model):
    """Owner-issued, single-use invitation; the bearer token is never stored."""
    email = models.EmailField(db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    division = models.CharField(max_length=40)
    role = models.CharField(max_length=20)
    invited_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_staff_invitations_issued"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT,
        related_name="etg_staff_invitations_accepted",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("email", "expires_at"), name="etg_inv_email_exp_idx"),
        ]

    @property
    def is_pending(self):
        from django.utils import timezone
        return (
            self.accepted_at is None
            and self.revoked_at is None
            and self.expires_at > timezone.now()
        )

    def __str__(self):
        return f"ETG invitation for {self.email} ({self.division}/{self.role})"


class ETGStaffInvitationEvent(models.Model):
    """Append-only audit history for ETG staff invitations."""
    invitation = models.ForeignKey(
        ETGStaffInvitation, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_invitation_events"
    )
    action = models.CharField(max_length=20)
    note = models.CharField(max_length=500, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        if self.pk:
            raise ValidationError("ETG invitation events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("ETG invitation events cannot be deleted.")

    def __str__(self):
        return f"Invitation #{self.invitation_id}: {self.action}"


class ETGInvitationAttempt(models.Model):
    """Privacy-preserving record used to throttle invitation-token submissions."""
    remote_hash = models.CharField(max_length=64)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=("remote_hash", "occurred_at"), name="etg_inv_try_ip_time_idx"),
        ]

class ETGStaffTask(models.Model):
    """A group-level work item, separate from marketplace orders and seller tasks."""

    class Status(models.TextChoices):
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        BLOCKED = "blocked", "Blocked"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    title = models.CharField(max_length=180)
    description = models.TextField(max_length=3000, blank=True)
    division = models.CharField(max_length=40)
    assigned_to = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_tasks_assigned"
    )
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_tasks_created"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TODO)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("due_date", "-created_at", "-pk")
        indexes = [
            models.Index(fields=("division", "status"), name="etg_task_div_status_idx"),
            models.Index(fields=("assigned_to", "status"), name="etg_task_user_status_idx"),
        ]

    def __str__(self):
        return self.title


class ETGStaffTaskEvent(models.Model):
    """Append-only history of ETG task creation and status/assignment changes."""
    task = models.ForeignKey(ETGStaffTask, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="etg_task_events")
    action = models.CharField(max_length=30)
    previous_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=1000, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        if self.pk:
            raise ValidationError("ETG task events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("ETG task events cannot be deleted.")

    def __str__(self):
        return f"Task #{self.task_id}: {self.action}"

class ETGStaffAttendance(models.Model):
    """Staff-entered daily attendance; no location tracking or background monitoring."""
    staff_member = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_attendance_records"
    )
    work_date = models.DateField()
    checked_in_at = models.DateTimeField()
    checked_out_at = models.DateTimeField(null=True, blank=True)
    staff_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-work_date", "-checked_in_at")
        constraints = [
            models.UniqueConstraint(
                fields=("staff_member", "work_date"),
                name="etg_one_attendance_per_day",
            ),
        ]
        indexes = [
            models.Index(fields=("work_date", "staff_member"), name="etg_att_date_user_idx"),
        ]

    def __str__(self):
        return f"{self.staff_member.username} — {self.work_date}"


class ETGStaffLeaveRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    staff_member = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_leave_requests"
    )
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=1500)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT,
        related_name="etg_leave_reviews",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ("-submitted_at",)
        indexes = [
            models.Index(fields=("status", "start_date"), name="etg_leave_status_start_idx"),
            models.Index(fields=("staff_member", "start_date"), name="etg_leave_user_start_idx"),
        ]

    def __str__(self):
        return f"{self.staff_member.username}: {self.start_date} to {self.end_date}"


class ETGStaffLeaveEvent(models.Model):
    request = models.ForeignKey(
        ETGStaffLeaveRequest, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_leave_events"
    )
    action = models.CharField(max_length=20)
    previous_status = models.CharField(max_length=12, blank=True)
    new_status = models.CharField(max_length=12)
    note = models.CharField(max_length=1000, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        if self.pk:
            raise ValidationError("ETG leave events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("ETG leave events cannot be deleted.")

    def __str__(self):
        return f"Leave request #{self.request_id}: {self.action}"



class ETGStrategicObjective(models.Model):
    """A measurable division objective, separate from marketplace transactions."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ACTIVE = "active", "Active"
        AT_RISK = "at_risk", "At risk"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField(max_length=180)
    description = models.TextField(max_length=3000, blank=True)
    division = models.CharField(max_length=40)
    owner = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_objectives_owned"
    )
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_objectives_created"
    )
    target_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    progress_percent = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("target_date", "-updated_at", "-pk")
        indexes = [
            models.Index(fields=("division", "status"), name="etg_obj_div_status_idx"),
            models.Index(fields=("owner", "status"), name="etg_obj_owner_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(progress_percent__gte=0, progress_percent__lte=100),
                name="etg_objective_progress_0_100",
            ),
        ]

    def __str__(self):
        return self.title


class ETGStrategicObjectiveEvent(models.Model):
    """Append-only objective creation and progress history."""
    objective = models.ForeignKey(
        ETGStrategicObjective, on_delete=models.PROTECT, related_name="events"
    )
    actor = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_objective_events"
    )
    action = models.CharField(max_length=24)
    previous_progress = models.PositiveSmallIntegerField(null=True, blank=True)
    new_progress = models.PositiveSmallIntegerField()
    note = models.CharField(max_length=1000, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        if self.pk:
            raise ValidationError("ETG objective events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("ETG objective events cannot be deleted.")

    def __str__(self):
        return f"Objective #{self.objective_id}: {self.action}"


class ETGAccessControlEvent(models.Model):
    """Append-only record of Group Owner appointments and ETG access changes."""
    class Action(models.TextChoices):
        HR_GRANTED = "hr_admin_granted", "HR administrator appointed"
        HR_REVOKED = "hr_admin_revoked", "HR administrator removed"
        DIVISION_GRANTED = "division_granted", "Division access granted"
        DIVISION_REVOKED = "division_revoked", "Division access revoked"
        PRODUCT_OWNER_GRANTED = "product_owner_granted", "Product owner appointed"
        PRODUCT_OWNER_REVOKED = "product_owner_revoked", "Product owner appointment revoked"

    actor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="etg_access_changes_made")
    target = models.ForeignKey(User, on_delete=models.PROTECT, related_name="etg_access_changes_received")
    action = models.CharField(max_length=32, choices=Action.choices)
    division = models.CharField(max_length=40, blank=True)
    role = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=500, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-occurred_at", "-pk")
        indexes = [
            models.Index(fields=("target", "occurred_at"), name="etg_access_target_time_idx"),
            models.Index(fields=("action", "occurred_at"), name="etg_access_action_time_idx"),
        ]

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        if self.pk:
            raise ValidationError("ETG access-control events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from django.core.exceptions import ValidationError
        raise ValidationError("ETG access-control events cannot be deleted.")

    def __str__(self):
        return f"{self.action}: user #{self.target_id} by user #{self.actor_id}"


class ETGProductOwnerAppointment(models.Model):
    """Current product-owner appointment; historical changes remain in access events."""
    product_slug = models.SlugField(max_length=80)
    owner = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_product_owner_appointments"
    )
    appointed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="etg_product_appointments_made"
    )
    appointed_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT,
        related_name="etg_product_appointments_revoked"
    )
    note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("product_slug", "-appointed_at", "-pk")
        constraints = [
            models.UniqueConstraint(
                fields=("product_slug",), condition=models.Q(is_active=True),
                name="etg_one_active_product_owner",
            ),
        ]
        indexes = [
            models.Index(fields=("product_slug", "is_active"), name="etg_prod_owner_active_idx"),
        ]

    def __str__(self):
        return f"{self.product_slug}: {self.owner.username}"
