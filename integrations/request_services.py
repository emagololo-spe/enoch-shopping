"""Transactional services for ETG integration request governance."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from users.models import ETGProductOwnerAppointment
from .request_models import IntegrationRequest, IntegrationRequestEvent
from .request_policy import validate_integration_request


def _is_group_owner(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and getattr(user, "is_active", False)
        and getattr(user, "is_superuser", False)
    )


def _require_group_owner(user):
    if not _is_group_owner(user):
        raise PermissionDenied("Only the ETG Group Owner may manage integration reviews and decisions.")


@transaction.atomic
def submit_integration_request(*, actor, payload):
    if not (
        getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_staff", False)
    ):
        raise PermissionDenied("Only active ETG staff may submit integration requests.")
    data = validate_integration_request(payload)
    appointment = ETGProductOwnerAppointment.objects.select_for_update().filter(
        product_slug=data["product_slug"], owner=actor, is_active=True,
    ).first()
    if appointment is None and not _is_group_owner(actor):
        raise PermissionDenied("An active product-owner appointment is required for this product.")

    request = IntegrationRequest.objects.create(
        **{key: value for key, value in data.items() if key in {
            "product_slug", "capability_name", "purpose", "provider_name",
            "documentation_url", "data_classification", "requested_scopes",
            "risk_flags", "data_fields", "auth_summary", "audit_summary",
            "failure_summary", "test_evidence_summary",
            "requires_security_review", "requires_finance_compliance_review",
        }},
        created_by=actor,
    )
    IntegrationRequestEvent.objects.create(
        request=request, actor=actor, action="submitted",
        from_status="", to_status=request.status,
        note="Request submitted for governance review.",
    )
    return request


@transaction.atomic
def transition_integration_request(*, actor, request_id, new_status, note="", reviewer_id=None):
    _require_group_owner(actor)
    try:
        request = IntegrationRequest.objects.select_for_update().get(pk=request_id)
    except (IntegrationRequest.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Integration request was not found.")

    allowed = {
        IntegrationRequest.Status.SUBMITTED: {
            IntegrationRequest.Status.IN_REVIEW,
            IntegrationRequest.Status.WITHDRAWN,
        },
        IntegrationRequest.Status.IN_REVIEW: {
            IntegrationRequest.Status.CHANGES_REQUESTED,
            IntegrationRequest.Status.RECOMMENDED,
            IntegrationRequest.Status.REJECTED,
        },
        IntegrationRequest.Status.CHANGES_REQUESTED: {
            IntegrationRequest.Status.IN_REVIEW,
            IntegrationRequest.Status.WITHDRAWN,
        },
        IntegrationRequest.Status.RECOMMENDED: {
            IntegrationRequest.Status.APPROVED,
            IntegrationRequest.Status.REJECTED,
            IntegrationRequest.Status.CHANGES_REQUESTED,
        },
    }
    if new_status not in allowed.get(request.status, set()):
        raise ValidationError("This integration request status transition is not allowed.")

    note = str(note or "").strip()
    if len(note) > 1000:
        raise ValidationError("Decision notes must be 1,000 characters or fewer.")
    if new_status in {
        IntegrationRequest.Status.CHANGES_REQUESTED,
        IntegrationRequest.Status.REJECTED,
        IntegrationRequest.Status.APPROVED,
    } and not note:
        raise ValidationError("A written reason is required for this decision.")

    reviewer = None
    if reviewer_id is not None:
        from users.models import User
        try:
            reviewer = User.objects.get(pk=reviewer_id, is_active=True, is_staff=True)
        except (User.DoesNotExist, TypeError, ValueError):
            raise ValidationError("Choose an active ETG staff reviewer.")
        if reviewer.pk == request.created_by_id:
            raise ValidationError("The request creator cannot review their own request.")

    old_status = request.status
    request.status = new_status
    if reviewer is not None:
        request.assigned_reviewer = reviewer
    if new_status in {IntegrationRequest.Status.APPROVED, IntegrationRequest.Status.REJECTED}:
        request.decision_by = actor
        request.decision_note = note
        request.decided_at = timezone.now()
    elif note:
        request.decision_note = note
    request.save(update_fields=(
        "status", "assigned_reviewer", "decision_by", "decision_note",
        "decided_at", "updated_at",
    ))
    IntegrationRequestEvent.objects.create(
        request=request, actor=actor, action=new_status,
        from_status=old_status, to_status=new_status, note=note,
    )
    return request
