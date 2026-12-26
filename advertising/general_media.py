"""Trusted attachment of quarantined general-media assets to advertising records.

This service never publishes media. Assets remain private until the independent
scan, moderation and delivery gates have all succeeded.
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from integrations.models import GeneralMediaAsset

from .models import AdCampaign, Banner, Sponsorship, VideoAd


# Explicit allow-list: callers cannot choose a model or field name dynamically.
_TARGETS = {
    "banner_image": (Banner, "media_asset", GeneralMediaAsset.AssetType.AD_BANNER, "image"),
    "video_file": (VideoAd, "video_media_asset", GeneralMediaAsset.AssetType.AD_VIDEO, "video"),
    "video_thumbnail": (VideoAd, "thumbnail_media_asset", GeneralMediaAsset.AssetType.AD_THUMBNAIL, "image"),
    "sponsor_logo": (Sponsorship, "logo_media_asset", GeneralMediaAsset.AssetType.SPONSOR_LOGO, "image"),
}
_ATTACHABLE_STATES = {
    GeneralMediaAsset.ProcessingStatus.QUARANTINED,
    GeneralMediaAsset.ProcessingStatus.QUEUED,
    GeneralMediaAsset.ProcessingStatus.CLEAN,
    GeneralMediaAsset.ProcessingStatus.RELEASED,
}


@transaction.atomic
def attach_general_media_to_advertising(
    asset_id, *, actor, creative_type, creative_id, slot,
):
    """Attach one owned, correctly typed media asset to an inactive creative.

    Advertisers may attach only their own assets to their own draft/rejected
    campaign creatives. Staff may perform the same action on the owner's
    behalf, but may not attach another advertiser's asset.
    """
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authentication is required to attach advertising media.")

    target = _TARGETS.get(slot)
    if not target:
        raise ValidationError("The requested advertising media slot is not supported.")
    model, field_name, expected_type, media_kind = target
    if creative_type != model.__name__.lower():
        raise ValidationError("The media slot does not match the advertising record type.")

    asset = GeneralMediaAsset.objects.select_for_update().get(pk=asset_id)
    creative = model.objects.select_for_update().select_related(
        "campaign" if model in (Banner, VideoAd) else "sponsor"
    ).get(pk=creative_id)

    owner = creative.campaign.advertiser if model in (Banner, VideoAd) else creative.sponsor
    if actor.pk != owner.pk and not actor.is_staff:
        raise PermissionDenied("You may only attach media to your own advertising records.")
    if asset.owner_id != owner.pk:
        raise PermissionDenied("The media asset must belong to the advertising record owner.")

    if asset.asset_type != expected_type:
        raise ValidationError("The media asset category does not match this advertising slot.")
    if not asset.content_type.startswith("image/" if media_kind == "image" else "video/"):
        raise ValidationError("The media content type does not match this advertising slot.")
    if (
        asset.storage_backend != "s3-media-quarantine"
        or not asset.private_object_key.startswith("media-quarantine/")
    ):
        raise ValidationError("Only assets stored in the private media quarantine can be attached.")
    if asset.processing_status not in _ATTACHABLE_STATES:
        raise ValidationError("This asset is infected, rejected, or has a failed scan and cannot be attached.")

    if model in (Banner, VideoAd):
        if creative.campaign.status not in {"draft", "rejected"}:
            raise ValidationError("Media can only be attached while the campaign is draft or rejected.")
        if creative.active:
            raise ValidationError("Active advertising creatives cannot have their media changed.")
    elif creative.active:
        raise ValidationError("Active sponsorships cannot have their logo changed.")

    current_asset_id = getattr(creative, f"{field_name}_id")
    if current_asset_id and current_asset_id != asset.pk:
        raise ValidationError("This advertising slot already has an asset. Use the approved replacement workflow.")

    parent_type = f"advertising.{model._meta.model_name}"
    if asset.parent_type and (
        asset.parent_type != parent_type or asset.parent_id != creative.pk
    ):
        raise ValidationError("This media asset is already associated with another parent record.")

    setattr(creative, field_name, asset)
    creative.save(update_fields=(field_name, "updated_at"))
    if not asset.parent_type:
        asset.parent_type = parent_type
        asset.parent_id = creative.pk
        asset.save(update_fields=("parent_type", "parent_id", "updated_at"))
    return creative
