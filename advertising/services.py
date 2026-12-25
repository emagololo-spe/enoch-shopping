from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import AdCampaign


@transaction.atomic
def submit_campaign(campaign, advertiser):
    """Move an owned draft/rejected campaign into the staff review queue."""
    locked = AdCampaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.advertiser_id != advertiser.pk:
        raise PermissionDenied("You do not own this campaign.")
    if locked.status not in {"draft", "rejected"}:
        raise ValidationError("Only draft or rejected campaigns can be submitted.")
    if locked.budget <= 0:
        raise ValidationError("Campaign budget must be greater than zero.")
    now = timezone.now()
    if locked.end_date <= now or locked.end_date <= locked.start_date:
        raise ValidationError("Campaign dates must define a valid future campaign period.")
    locked.status = "pending_review"
    locked.save(update_fields=["status", "updated_at"])
    return locked


@transaction.atomic
def review_campaign(campaign, reviewer, decision, reason=""):
    """Record a staff decision; approval never activates or bills a campaign."""
    if not reviewer.is_authenticated or not reviewer.is_staff:
        raise PermissionDenied("Only authorised staff may review campaigns.")
    if decision not in {"approved", "rejected"}:
        raise ValidationError("Decision must be approved or rejected.")
    reason = (reason or "").strip()
    if decision == "rejected" and not reason:
        raise ValidationError("A reason is required when rejecting a campaign.")

    locked = AdCampaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.status != "pending_review":
        raise ValidationError("Only campaigns awaiting review can be reviewed.")
    locked.status = decision
    locked.save(update_fields=["status", "updated_at"])

    LogEntry.objects.create(
        user_id=reviewer.pk,
        content_type=ContentType.objects.get_for_model(locked),
        object_id=str(locked.pk),
        object_repr=str(locked)[:200],
        action_flag=CHANGE,
        change_message=(
            f"Advertising review: {decision}. "
            f"Reason: {reason or 'Approved; billing verification remains required.'}"
        ),
    )
    return locked

@transaction.atomic
def pause_campaign(campaign, actor):
    """Pause only a genuinely active campaign and record the operator action."""
    if not actor.is_authenticated:
        raise PermissionDenied("Authentication is required.")
    locked = AdCampaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.advertiser_id != actor.pk and not actor.is_staff:
        raise PermissionDenied("You do not have permission to pause this campaign.")
    if locked.status != "active":
        raise ValidationError("Only active campaigns can be paused.")
    locked.status = "paused"
    locked.save(update_fields=["status", "updated_at"])
    LogEntry.objects.create(
        user_id=actor.pk,
        content_type=ContentType.objects.get_for_model(locked),
        object_id=str(locked.pk),
        object_repr=str(locked)[:200],
        action_flag=CHANGE,
        change_message="Advertising campaign paused by authorised operator.",
    )
    return locked
