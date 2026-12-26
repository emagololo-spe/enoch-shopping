"""Controlled incident lifecycle with append-only audit events."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
import logging

from users.access_control import has_division_access

from .models import ETGOperationalIncident, ETGOperationalIncidentEvent

logger = logging.getLogger(__name__)


def _queue_incident_notifications(users, incident, title, message):
    """Create private in-app alerts after the incident transaction commits."""
    recipient_ids = sorted({user.pk for user in users if user and getattr(user, "is_active", False)})
    if not recipient_ids:
        return

    def deliver():
        from django.contrib.auth import get_user_model
        from notifications.services import create_notification
        recipients = get_user_model().objects.filter(pk__in=recipient_ids, is_active=True)
        for recipient in recipients:
            try:
                create_notification(
                    recipient, title, message,
                    notification_type="system",
                    related_id=incident.pk,
                    related_type="operational_incident",
                )
            except Exception:
                logger.exception("Could not deliver ETG incident notification for incident %s", incident.pk)

    transaction.on_commit(deliver)


def _incident_supervisors():
    from django.contrib.auth import get_user_model
    return get_user_model().objects.filter(
        is_active=True, is_staff=True,
        groups__name__in=(
            "ETG:DIVISION:infrastructure:supervisor",
            "ETG:DIVISION:infrastructure:owner",
            "ETG:GROUP:ADMIN",
        ),
    ).distinct()


def _incident_owners(incident):
    return [incident.created_by, incident.assigned_to]


def _require_incident_staff(actor, minimum_role="staff"):
    if not has_division_access(actor, "infrastructure", minimum_role):
        raise PermissionDenied("Infrastructure incident access is required.")


def _event(incident, actor, action, note=""):
    ETGOperationalIncidentEvent.objects.create(
        incident=incident, actor=actor, action=action, note=(note or "").strip()[:1000],
    )


@transaction.atomic
def create_operational_incident(*, actor, title, summary, source, severity="medium", source_key=None):
    _require_incident_staff(actor, "staff")
    title = (title or "").strip()
    summary = (summary or "").strip()
    source = (source or "").strip().lower()
    if not title or len(title) > 160 or not summary or len(summary) > 1000:
        raise ValidationError("A title and summary within the allowed lengths are required.")
    if not source or len(source) > 80:
        raise ValidationError("A valid incident source is required.")
    if severity not in ETGOperationalIncident.Severity.values:
        raise ValidationError("Unsupported incident severity.")
    if source_key is not None and (not isinstance(source_key, str) or len(source_key) > 64):
        raise ValidationError("Invalid incident source reference.")
    incident = ETGOperationalIncident.objects.create(
        title=title, summary=summary, source=source, severity=severity,
        source_key=source_key, created_by=actor,
    )
    _event(incident, actor, ETGOperationalIncidentEvent.Action.CREATED)
    _queue_incident_notifications(
        _incident_supervisors(), incident, "New ETG operational incident",
        f"{incident.get_severity_display()} incident recorded: {incident.title}",
    )
    return incident


@transaction.atomic
def acknowledge_operational_incident(*, incident_id, actor, note=""):
    _require_incident_staff(actor, "staff")
    incident = ETGOperationalIncident.objects.select_for_update().get(pk=incident_id)
    if incident.status != ETGOperationalIncident.Status.OPEN:
        raise ValidationError("Only open incidents can be acknowledged.")
    incident.status = ETGOperationalIncident.Status.ACKNOWLEDGED
    incident.acknowledged_by = actor
    incident.acknowledged_at = timezone.now()
    incident.save(update_fields=("status", "acknowledged_by", "acknowledged_at", "updated_at"))
    _event(incident, actor, ETGOperationalIncidentEvent.Action.ACKNOWLEDGED, note)
    _queue_incident_notifications(
        _incident_owners(incident), incident, "ETG incident acknowledged",
        f"Your incident has been acknowledged: {incident.title}",
    )
    return incident


@transaction.atomic
def assign_operational_incident(*, incident_id, actor, assignee):
    _require_incident_staff(actor, "supervisor")
    incident = ETGOperationalIncident.objects.select_for_update().get(pk=incident_id)
    if not assignee or not has_division_access(assignee, "infrastructure", "staff"):
        raise ValidationError("Assignee must have Infrastructure staff access.")
    if incident.status == ETGOperationalIncident.Status.RESOLVED:
        raise ValidationError("Resolved incidents cannot be reassigned.")
    incident.assigned_to = assignee
    incident.save(update_fields=("assigned_to", "updated_at"))
    _event(incident, actor, ETGOperationalIncidentEvent.Action.ASSIGNED, f"Assigned to infrastructure user {assignee.pk}.")
    _queue_incident_notifications(
        [assignee], incident, "ETG incident assigned to you",
        f"You have been assigned an operational incident: {incident.title}",
    )
    return incident


@transaction.atomic
def resolve_operational_incident(*, incident_id, actor, note):
    _require_incident_staff(actor, "supervisor")
    note = (note or "").strip()
    if len(note) < 5 or len(note) > 1000:
        raise ValidationError("A resolution note of at least 5 characters is required.")
    incident = ETGOperationalIncident.objects.select_for_update().get(pk=incident_id)
    if incident.status == ETGOperationalIncident.Status.RESOLVED:
        raise ValidationError("Incident is already resolved.")
    incident.status = ETGOperationalIncident.Status.RESOLVED
    incident.resolved_by = actor
    incident.resolved_at = timezone.now()
    incident.resolution_note = note
    incident.save(update_fields=("status", "resolved_by", "resolved_at", "resolution_note", "updated_at"))
    _event(incident, actor, ETGOperationalIncidentEvent.Action.RESOLVED, note)
    _queue_incident_notifications(
        _incident_owners(incident), incident, "ETG incident resolved",
        f"The operational incident has been marked resolved: {incident.title}",
    )
    return incident


@transaction.atomic
def reopen_operational_incident(*, incident_id, actor, note):
    _require_incident_staff(actor, "supervisor")
    note = (note or "").strip()
    if len(note) < 5 or len(note) > 1000:
        raise ValidationError("A reopening note of at least 5 characters is required.")
    incident = ETGOperationalIncident.objects.select_for_update().get(pk=incident_id)
    if incident.status != ETGOperationalIncident.Status.RESOLVED:
        raise ValidationError("Only resolved incidents can be reopened.")
    incident.status = ETGOperationalIncident.Status.OPEN
    incident.acknowledged_by = None
    incident.acknowledged_at = None
    incident.resolved_by = None
    incident.resolved_at = None
    incident.resolution_note = ""
    incident.save(update_fields=(
        "status", "acknowledged_by", "acknowledged_at", "resolved_by",
        "resolved_at", "resolution_note", "updated_at",
    ))
    _event(incident, actor, ETGOperationalIncidentEvent.Action.REOPENED, note)
    _queue_incident_notifications(
        list(_incident_owners(incident)) + list(_incident_supervisors()),
        incident, "ETG incident reopened",
        f"An operational incident has been reopened: {incident.title}",
    )
    return incident
