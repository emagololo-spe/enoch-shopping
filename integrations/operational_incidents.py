"""Controlled incident lifecycle with append-only audit events."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from users.access_control import has_division_access

from .models import ETGOperationalIncident, ETGOperationalIncidentEvent


def _require_incident_staff(actor, minimum_role="staff"):
    if not has_division_access(actor, "infrastructure", minimum_role):
        raise PermissionDenied("Infrastructure incident access is required.")


def _event(incident, actor, action, note=""):
    ETGOperationalIncidentEvent.objects.create(
        incident=incident, actor=actor, action=action, note=(note or "").strip()[:1000],
    )


@transaction.atomic
def create_operational_incident(*, actor, title, summary, source, severity="medium"):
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
    incident = ETGOperationalIncident.objects.create(
        title=title, summary=summary, source=source, severity=severity, created_by=actor,
    )
    _event(incident, actor, ETGOperationalIncidentEvent.Action.CREATED)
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
    return incident
