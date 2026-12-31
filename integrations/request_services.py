"""Transactional services for ETG integration request governance."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from users.models import ETGProductOwnerAppointment
from .request_models import IntegrationRequest, IntegrationRequestEvent, IntegrationRequestReview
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

    if new_status == IntegrationRequest.Status.APPROVED:
        required_reviews = []
        if request.requires_security_review:
            required_reviews.append(IntegrationRequestReview.ReviewType.SECURITY)
        if request.requires_finance_compliance_review:
            required_reviews.append(IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE)
        approved_types = set(request.reviews.filter(status=IntegrationRequestReview.Status.APPROVED).values_list("review_type", flat=True))
        if any(review_type not in approved_types for review_type in required_reviews):
            raise ValidationError("Required independent security and Finance/compliance reviews must be approved before Group Owner approval.")

    note = str(note or "").strip()
    if len(note) > 1000:
        raise ValidationError("Decision notes must be 1,000 characters or fewer.")
    if new_status in {
        IntegrationRequest.Status.CHANGES_REQUESTED,
        IntegrationRequest.Status.REJECTED,
        IntegrationRequest.Status.APPROVED,
    } and not note:
        raise ValidationError("A written reason is required for this decision.")

    if reviewer_id is not None:
        raise ValidationError("Use the independent Security or Finance review assignment workflow.")

    old_status = request.status
    request.status = new_status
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



def _review_division(review_type):
    if review_type == IntegrationRequestReview.ReviewType.SECURITY:
        return "cybersecurity"
    if review_type == IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE:
        return "finance"
    raise ValidationError("Choose a supported review type.")


@transaction.atomic
def assign_integration_request_review(*, actor, request_id, review_type, reviewer_id):
    """Group Owner assigns a scoped independent reviewer to a request."""
    _require_group_owner(actor)
    from users.access_control import has_division_access
    try:
        request = IntegrationRequest.objects.select_for_update().get(pk=request_id)
    except (IntegrationRequest.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Integration request was not found.")
    if request.status in {IntegrationRequest.Status.APPROVED, IntegrationRequest.Status.REJECTED, IntegrationRequest.Status.WITHDRAWN}:
        raise ValidationError("Closed integration requests cannot receive new reviews.")
    division = _review_division(review_type)
    try:
        from users.models import User
        reviewer = User.objects.select_for_update().get(pk=reviewer_id, is_active=True, is_staff=True, is_superuser=False)
    except (User.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Choose an active non-owner ETG staff reviewer.")
    if reviewer.pk == request.created_by_id:
        raise ValidationError("The request creator cannot independently review their own request.")
    if not has_division_access(reviewer, division, "supervisor"):
        raise ValidationError(f"The reviewer must hold {division} supervisor access.")
    if review_type == IntegrationRequestReview.ReviewType.SECURITY and not request.requires_security_review:
        raise ValidationError("This request has no flagged security review requirement.")
    if review_type == IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE and not request.requires_finance_compliance_review:
        raise ValidationError("This request has no flagged Finance/compliance review requirement.")
    review, created = IntegrationRequestReview.objects.get_or_create(
        request=request, review_type=review_type,
        defaults={"reviewer": reviewer, "assigned_by": actor},
    )
    if not created:
        review.reviewer = reviewer
        review.assigned_by = actor
        review.status = IntegrationRequestReview.Status.PENDING
        review.note = ""
        review.reviewed_at = None
        review.save(update_fields=("reviewer", "assigned_by", "status", "note", "reviewed_at", "updated_at"))
    request.assigned_reviewer = reviewer
    request.save(update_fields=("assigned_reviewer", "updated_at"))
    IntegrationRequestEvent.objects.create(
        request=request, actor=actor, action=f"{review_type}_assigned",
        from_status=request.status, to_status=request.status,
        note=f"Assigned independent {review_type} review to staff account #{reviewer.pk}.",
    )
    return review


@transaction.atomic
def submit_integration_review(*, actor, review_id, outcome, note):
    """Allow only the assigned reviewer with current scoped authority to record a review."""
    from users.access_control import has_division_access
    try:
        review = IntegrationRequestReview.objects.select_for_update().select_related("request").get(pk=review_id)
    except (IntegrationRequestReview.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Integration review was not found.")
    if not getattr(actor, "is_authenticated", False) or not getattr(actor, "is_active", False) or not getattr(actor, "is_staff", False):
        raise PermissionDenied("Active ETG staff access is required.")
    if review.reviewer_id != actor.pk:
        raise PermissionDenied("Only the assigned reviewer may submit this review.")
    if review.request.status in {IntegrationRequest.Status.APPROVED, IntegrationRequest.Status.REJECTED, IntegrationRequest.Status.WITHDRAWN}:
        raise ValidationError("Closed integration requests cannot receive review submissions.")
    division = _review_division(review.review_type)
    if not has_division_access(actor, division, "supervisor"):
        raise PermissionDenied("Your required division supervisor access is no longer active.")
    if review.status != IntegrationRequestReview.Status.PENDING:
        raise ValidationError("This review has already been completed.")
    if outcome not in {
        IntegrationRequestReview.Status.APPROVED,
        IntegrationRequestReview.Status.CHANGES_REQUESTED,
        IntegrationRequestReview.Status.REJECTED,
    }:
        raise ValidationError("Choose a valid review outcome.")
    note = str(note or "").strip()
    if not note:
        raise ValidationError("A written review finding is required.")
    if len(note) > 1500:
        raise ValidationError("Review findings must be 1,500 characters or fewer.")
    review.status = outcome
    review.note = note
    review.reviewed_at = timezone.now()
    review.save(update_fields=("status", "note", "reviewed_at", "updated_at"))
    IntegrationRequestEvent.objects.create(
        request=review.request, actor=actor, action=f"{review.review_type}_{outcome}",
        from_status=review.request.status, to_status=review.request.status,
        note=note,
    )
    return review


RELEASE_CHECK_FIELDS = (
    "sandbox_tested",
    "contract_tests_passed",
    "credentials_in_secret_manager",
    "callback_authentication_verified",
    "replay_protection_verified",
    "least_privilege_verified",
    "privacy_review_completed",
    "monitoring_and_alerts_configured",
    "rollback_plan_tested",
    "reconciliation_plan_verified",
)


@transaction.atomic
def save_integration_release_assessment(*, actor, request_id, checks, evidence_summary, evidence_url="", ready_for_staging=False):
    """Record release evidence; Group Owner alone may mark isolated staging ready."""
    from urllib.parse import urlparse
    from .request_models import IntegrationReleaseGate, IntegrationReleaseGateEvent

    if not (
        getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_staff", False)
    ):
        raise PermissionDenied("Active ETG staff access is required.")
    try:
        request = IntegrationRequest.objects.select_for_update().get(pk=request_id)
    except (IntegrationRequest.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Integration request was not found.")
    if request.status != IntegrationRequest.Status.APPROVED:
        raise ValidationError("Only Group Owner-approved requests can enter release assessment.")
    if not _is_group_owner(actor):
        appointment = ETGProductOwnerAppointment.objects.filter(
            product_slug=request.product_slug, owner=actor, is_active=True,
        ).exists()
        if not appointment:
            raise PermissionDenied("Only the appointed product owner or Group Owner may submit release evidence.")
    if not isinstance(checks, dict) or set(checks) != set(RELEASE_CHECK_FIELDS):
        raise ValidationError("Provide every required release checklist item.")
    if any(type(checks[field]) is not bool for field in RELEASE_CHECK_FIELDS):
        raise ValidationError("Release checklist values must be true or false.")
    summary = str(evidence_summary or "").strip()
    if not summary or len(summary) > 2000:
        raise ValidationError("Provide a concise evidence summary (maximum 2,000 characters).")
    evidence_url = str(evidence_url or "").strip()
    if evidence_url:
        parsed = urlparse(evidence_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValidationError("Evidence links must be public HTTPS references.")
    if ready_for_staging:
        _require_group_owner(actor)
        if not all(checks.values()):
            raise ValidationError("Every release gate must pass before isolated staging readiness can be approved.")
        required_reviews = []
        if request.requires_security_review:
            required_reviews.append(IntegrationRequestReview.ReviewType.SECURITY)
        if request.requires_finance_compliance_review:
            required_reviews.append(IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE)
        approved = set(request.reviews.filter(status=IntegrationRequestReview.Status.APPROVED).values_list("review_type", flat=True))
        if any(item not in approved for item in required_reviews):
            raise ValidationError("All required specialist reviews must remain approved.")
    gate, created = IntegrationReleaseGate.objects.get_or_create(
        request=request,
        defaults={"assessed_by": actor},
    )
    for field, value in checks.items():
        setattr(gate, field, value)
    gate.evidence_summary = summary
    gate.evidence_url = evidence_url
    gate.assessed_by = actor
    gate.status = IntegrationReleaseGate.Status.READY_FOR_STAGING if ready_for_staging else IntegrationReleaseGate.Status.DRAFT
    gate.save()
    IntegrationReleaseGateEvent.objects.create(
        gate=gate, actor=actor,
        action="ready_for_staging" if ready_for_staging else "assessment_saved",
        note=summary[:1000],
    )
    return gate
