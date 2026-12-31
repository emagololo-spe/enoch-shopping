from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from users.access_control import has_division_access
from .models import AdCampaign, AdCampaignInvoice, AdBillingEvent, Banner, VideoAd, ProductPromotion


def _require_division_supervisor(actor, division, message):
    if not has_division_access(actor, division, "supervisor"):
        raise PermissionDenied(message)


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
    creative_count = (
        Banner.objects.filter(campaign=locked).count()
        + VideoAd.objects.filter(campaign=locked).count()
        + ProductPromotion.objects.filter(campaign=locked).count()
    )
    if creative_count == 0:
        raise ValidationError("Add at least one banner, video ad or product promotion before submitting.")
    now = timezone.now()
    if locked.end_date <= now or locked.end_date <= locked.start_date:
        raise ValidationError("Campaign dates must define a valid future campaign period.")
    locked.status = "pending_review"
    locked.save(update_fields=["status", "updated_at"])
    return locked


@transaction.atomic
def review_campaign(campaign, reviewer, decision, reason=""):
    """Record a staff decision; approval never activates or bills a campaign."""
    _require_division_supervisor(
        reviewer, "advertising",
        "Advertising supervisor access is required to review campaigns.",
    )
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
    if locked.advertiser_id != actor.pk:
        _require_division_supervisor(
            actor, "advertising",
            "Advertising supervisor access is required to pause another advertiser's campaign.",
        )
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



@transaction.atomic
def issue_campaign_invoice(campaign, advertiser):
    """Create one UGX invoice for an approved campaign, without claiming payment."""
    locked = AdCampaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.advertiser_id != advertiser.pk:
        raise PermissionDenied("You do not own this campaign.")
    if locked.status != "approved":
        raise ValidationError("Only approved campaigns can be invoiced.")
    if locked.budget <= 0:
        raise ValidationError("Campaign budget must be greater than zero.")
    invoice, created = AdCampaignInvoice.objects.get_or_create(
        campaign=locked,
        defaults={
            "amount": locked.budget,
            "currency": "UGX",
            "issued_by": advertiser,
        },
    )
    if created:
        AdBillingEvent.objects.create(
            invoice=invoice, actor=advertiser, event_type="invoice_issued",
            note="UGX campaign invoice issued; payment is not yet verified.",
        )
    elif invoice.amount != locked.budget or invoice.currency != "UGX":
        raise ValidationError("Existing invoice does not match the campaign budget.")
    return invoice


@transaction.atomic
def submit_campaign_payment_reference(invoice, advertiser, payment_method, payment_reference):
    """Record an advertiser's claimed payment reference; this never marks an invoice paid."""
    method = (payment_method or "").strip().lower()
    reference = (payment_reference or "").strip()
    allowed_methods = {"mobile_money", "bank_transfer", "card", "cash"}
    if method not in allowed_methods:
        raise ValidationError("Choose a supported payment method.")
    if not reference or len(reference) > 160:
        raise ValidationError("Enter a valid payment reference (maximum 160 characters).")
    locked = AdCampaignInvoice.objects.select_for_update().select_related("campaign").get(pk=invoice.pk)
    if locked.campaign.advertiser_id != advertiser.pk:
        raise PermissionDenied("You do not own this invoice.")
    if locked.status != AdCampaignInvoice.Status.PENDING:
        raise ValidationError("Only pending invoices can receive a payment reference.")
    note = f"Advertiser payment reference submitted · method={method} · reference={reference}"
    if AdBillingEvent.objects.filter(
        event_type="payment_reference_submitted",
        note__iendswith=f"reference={reference}",
    ).exists():
        raise ValidationError("This payment reference has already been submitted.")
    AdBillingEvent.objects.create(
        invoice=locked, actor=advertiser,
        event_type="payment_reference_submitted", note=note,
    )
    return locked


@transaction.atomic
def verify_campaign_payment(invoice, reviewer, payment_method, payment_reference):
    """Staff records an independently confirmed receipt; no client can self-mark paid."""
    _require_division_supervisor(
        reviewer, "finance",
        "Finance supervisor access is required to verify campaign payments.",
    )
    method = (payment_method or "").strip().lower()
    reference = (payment_reference or "").strip()
    allowed_methods = {"mobile_money", "bank_transfer", "card", "cash"}
    if method not in allowed_methods:
        raise ValidationError("Choose a supported payment method.")
    if not reference or len(reference) > 160:
        raise ValidationError("A valid payment reference is required.")
    locked = AdCampaignInvoice.objects.select_for_update().select_related("campaign").get(pk=invoice.pk)
    if locked.status != AdCampaignInvoice.Status.PENDING:
        raise ValidationError("Only unpaid invoices can be verified.")
    if locked.campaign.status != "approved":
        raise ValidationError("The campaign must remain approved before payment verification.")
    if AdCampaignInvoice.objects.filter(
        payment_reference=reference, status=AdCampaignInvoice.Status.PAID,
    ).exclude(pk=locked.pk).exists():
        raise ValidationError("This payment reference has already been used.")
    locked.status = AdCampaignInvoice.Status.PAID
    locked.payment_method = method
    locked.payment_reference = reference
    locked.verified_by = reviewer
    locked.verified_at = timezone.now()
    try:
        with transaction.atomic():
            locked.save(update_fields=[
                "status", "payment_method", "payment_reference",
                "verified_by", "verified_at",
            ])
    except IntegrityError:
        raise ValidationError("This payment reference has already been used.")
    AdBillingEvent.objects.create(
        invoice=locked, actor=reviewer, event_type="payment_verified",
        note=f"Finance staff verified {method} receipt reference {reference}.",
    )
    return locked


@transaction.atomic
def activate_paid_campaign(campaign, reviewer):
    """Activate only an approved, paid and currently schedulable campaign."""
    _require_division_supervisor(
        reviewer, "finance",
        "Finance supervisor access is required to activate paid campaigns.",
    )
    locked = AdCampaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.status != "approved":
        raise ValidationError("Only approved campaigns can be activated.")
    try:
        invoice = AdCampaignInvoice.objects.select_for_update().get(campaign=locked)
    except AdCampaignInvoice.DoesNotExist:
        raise ValidationError("A campaign invoice is required before activation.")
    if invoice.status != AdCampaignInvoice.Status.PAID or not invoice.verified_at:
        raise ValidationError("Verified campaign payment is required before activation.")
    now = timezone.now()
    if locked.end_date <= now or locked.start_date > now:
        raise ValidationError("Campaign is outside its active schedule.")
    # Linked quarantine media may be used only after its independent scan,
    # moderation and release gates have all completed. Public delivery checks
    # these conditions again on every request.
    linked_assets = []
    linked_assets.extend(
        Banner.objects.filter(campaign=locked, media_asset__isnull=False)
        .values_list("media_asset_id", flat=True)
    )
    linked_assets.extend(
        VideoAd.objects.filter(campaign=locked, video_media_asset__isnull=False)
        .values_list("video_media_asset_id", flat=True)
    )
    linked_assets.extend(
        VideoAd.objects.filter(campaign=locked, thumbnail_media_asset__isnull=False)
        .values_list("thumbnail_media_asset_id", flat=True)
    )
    if linked_assets:
        from integrations.models import GeneralMediaAsset
        ready_count = GeneralMediaAsset.objects.filter(
            pk__in=linked_assets,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at__isnull=False,
            moderation_reviewed_at__isnull=False,
            moderation_reviewed_by__isnull=False,
            released_at__isnull=False,
            scanner_name__gt="",
            scan_reference__gt="",
        ).count()
        if ready_count != len(set(linked_assets)):
            raise ValidationError(
                "Every linked advertising asset must pass malware scanning, moderation and release before campaign activation."
            )
    creatives = (
        Banner.objects.filter(campaign=locked).count()
        + VideoAd.objects.filter(campaign=locked).count()
        + ProductPromotion.objects.filter(campaign=locked).count()
    )
    if creatives == 0:
        raise ValidationError("Add at least one campaign creative before activation.")
    locked.status = "active"
    locked.save(update_fields=["status", "updated_at"])
    Banner.objects.filter(campaign=locked).update(active=True)
    VideoAd.objects.filter(campaign=locked).update(active=True)
    ProductPromotion.objects.filter(campaign=locked).update(active=True)
    AdBillingEvent.objects.create(
        invoice=invoice, actor=reviewer, event_type="campaign_activated",
        note="Campaign activated after staff payment verification and schedule checks.",
    )
    LogEntry.objects.create(
        user_id=reviewer.pk,
        content_type=ContentType.objects.get_for_model(locked),
        object_id=str(locked.pk),
        object_repr=str(locked)[:200],
        action_flag=CHANGE,
        change_message="Campaign activated after verified billing.",
    )
    return locked
