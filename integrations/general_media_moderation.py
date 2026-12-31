"""Authorised moderation and release transitions for quarantined general media.

A clean malware scan is necessary but not sufficient for publication. This
service is internal; it exposes no public URL or download endpoint.
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import GeneralMediaAsset, GeneralMediaModerationEvent


@transaction.atomic
def _require_media_moderator(actor):
    from users.access_control import has_division_access

    if not has_division_access(actor, "media", "supervisor"):
        raise PermissionDenied("ETG Media supervisor access is required for media moderation.")


def moderate_general_media_asset(asset_id, *, actor, decision, note=""):
    _require_media_moderator(actor)
    if decision not in {"approve", "reject"}:
        raise ValidationError("Choose approve or reject.")
    note = (note or "").strip()
    if len(note) > 500:
        raise ValidationError("Moderation note cannot exceed 500 characters.")
    if decision == "reject" and len(note) < 5:
        raise ValidationError("A rejection reason of at least five characters is required.")

    asset = GeneralMediaAsset.objects.select_for_update().get(pk=asset_id)
    if asset.processing_status in {
        GeneralMediaAsset.ProcessingStatus.RELEASED,
        GeneralMediaAsset.ProcessingStatus.REJECTED,
        GeneralMediaAsset.ProcessingStatus.SCANNING,
    }:
        raise ValidationError("This media asset is not available for moderation.")
    if decision == "approve":
        if asset.processing_status != GeneralMediaAsset.ProcessingStatus.CLEAN:
            raise ValidationError("Only malware-scan-clean media can be approved.")
        asset.moderation_status = GeneralMediaAsset.ModerationStatus.APPROVED
        action = GeneralMediaModerationEvent.Action.APPROVED
    else:
        asset.processing_status = GeneralMediaAsset.ProcessingStatus.REJECTED
        asset.moderation_status = GeneralMediaAsset.ModerationStatus.REJECTED
        action = GeneralMediaModerationEvent.Action.REJECTED

    asset.moderation_reviewed_by = actor
    asset.moderation_reviewed_at = timezone.now()
    asset.moderation_note = note
    asset.full_clean()
    asset.save(update_fields=(
        "processing_status", "moderation_status", "moderation_reviewed_by",
        "moderation_reviewed_at", "moderation_note", "updated_at",
    ))
    GeneralMediaModerationEvent.objects.create(
        asset=asset, actor=actor, action=action, note=note,
    )
    return asset


@transaction.atomic
def release_approved_general_media_asset(asset_id, *, actor, note=""):
    """Mark approved clean media released; does not make a public URL."""
    _require_media_moderator(actor)
    note = (note or "").strip()
    if len(note) > 500:
        raise ValidationError("Release note cannot exceed 500 characters.")

    asset = GeneralMediaAsset.objects.select_for_update().get(pk=asset_id)
    if (
        asset.processing_status != GeneralMediaAsset.ProcessingStatus.CLEAN
        or asset.moderation_status != GeneralMediaAsset.ModerationStatus.APPROVED
        or not asset.scanned_at
        or not asset.moderation_reviewed_at
    ):
        raise ValidationError("Release requires a completed clean scan and recorded moderation approval.")
    asset.processing_status = GeneralMediaAsset.ProcessingStatus.RELEASED
    asset.released_at = timezone.now()
    asset.full_clean()
    asset.save(update_fields=("processing_status", "released_at", "updated_at"))
    GeneralMediaModerationEvent.objects.create(
        asset=asset, actor=actor,
        action=GeneralMediaModerationEvent.Action.RELEASED, note=note,
    )
    return asset
