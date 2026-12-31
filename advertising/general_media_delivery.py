"""Controlled public delivery for advertising media.

Public access is resolved through an active creative, never by arbitrary asset ID.
"""
import re

from django.conf import settings
from django.utils import timezone

from advertising.models import Banner, VideoAd, Sponsorship, AdCampaignInvoice
from integrations.general_media_storage import (
    _build_s3_client, verify_general_media_storage,
)
from integrations.models import GeneralMediaAsset, GeneralMediaPublicAccessEvent


class AdvertisingMediaDeliveryError(Exception):
    """The requested creative is not eligible for public media delivery."""


class AdvertisingMediaRangeNotSatisfiable(AdvertisingMediaDeliveryError):
    """A single requested byte range cannot be served for this asset."""

    def __init__(self, size):
        self.size = size
        super().__init__("Requested byte range is not satisfiable.")


_TARGETS = {
    ("banner", "image"): (Banner, "media_asset", GeneralMediaAsset.AssetType.AD_BANNER, {"image/png", "image/jpeg", "image/webp"}),
    ("videoad", "video_file"): (VideoAd, "video_media_asset", GeneralMediaAsset.AssetType.AD_VIDEO, {"video/mp4", "video/webm"}),
    ("videoad", "thumbnail"): (VideoAd, "thumbnail_media_asset", GeneralMediaAsset.AssetType.AD_THUMBNAIL, {"image/png", "image/jpeg", "image/webp"}),
    ("sponsorship", "logo"): (Sponsorship, "logo_media_asset", GeneralMediaAsset.AssetType.SPONSOR_LOGO, {"image/png", "image/jpeg", "image/webp"}),
}


def _creative_is_public(creative, creative_type, now):
    if creative_type == "sponsorship":
        return bool(creative.active and creative.start_date <= now <= creative.end_date)
    campaign = creative.campaign
    if not (
        creative.active and campaign.status == "active"
        and campaign.start_date <= now <= campaign.end_date
    ):
        return False
    try:
        invoice = campaign.invoice
    except AdCampaignInvoice.DoesNotExist:
        return False
    return invoice.status == AdCampaignInvoice.Status.PAID and bool(invoice.verified_at)


def _parse_single_byte_range(range_header, size):
    """Return (start, end) for one valid HTTP byte range, or None."""
    if not range_header:
        return None
    if (
        len(range_header) > 128
        or not range_header.startswith("bytes=")
        or "," in range_header
    ):
        raise AdvertisingMediaRangeNotSatisfiable(size)
    value = range_header[6:].strip()
    if len(value) > 64 or value.count("-") != 1:
        raise AdvertisingMediaRangeNotSatisfiable(size)
    first, last = value.split("-", 1)
    if not first and not last:
        raise AdvertisingMediaRangeNotSatisfiable(size)
    if any(part and (not part.isascii() or not part.isdigit()) for part in (first, last)):
        raise AdvertisingMediaRangeNotSatisfiable(size)
    if not first:
        suffix = int(last)
        if suffix <= 0:
            raise AdvertisingMediaRangeNotSatisfiable(size)
        start, end = max(0, size - suffix), size - 1
    else:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
        if start >= size or end < start:
            raise AdvertisingMediaRangeNotSatisfiable(size)
    return start, end


def open_public_advertising_media(
    creative_type, creative_id, slot, *, client=None, range_header=None,
):
    """Open a verified object stream only when its exact parent creative is public."""
    target = _TARGETS.get((creative_type, slot))
    if not target or not str(creative_id).isdigit() or int(creative_id) < 1:
        raise AdvertisingMediaDeliveryError("Media not found.")
    model, relation, expected_type, allowed_types = target
    creative = model.objects.select_related(
        relation, "campaign__invoice"
    ).filter(pk=int(creative_id)).first() if creative_type != "sponsorship" else model.objects.select_related(relation).filter(pk=int(creative_id)).first()
    if creative is None or not _creative_is_public(creative, creative_type, timezone.now()):
        raise AdvertisingMediaDeliveryError("Media not found.")
    asset = getattr(creative, relation, None)
    if asset is None:
        raise AdvertisingMediaDeliveryError("Media not found.")
    if (
        asset.asset_type != expected_type
        or asset.content_type not in allowed_types
        or asset.processing_status != GeneralMediaAsset.ProcessingStatus.RELEASED
        or asset.moderation_status != GeneralMediaAsset.ModerationStatus.APPROVED
        or not asset.scanner_name or not asset.scan_reference
        or not asset.scanned_at or not asset.moderation_reviewed_at
        or not asset.moderation_reviewed_by_id or not asset.released_at
        or not re.fullmatch(r"[a-fA-F0-9]{64}", asset.sha256_checksum or "")
        or asset.file_size_bytes < 1
        or asset.storage_backend != "s3-media-quarantine"
        or not asset.private_object_key.startswith("media-quarantine/")
        or asset.private_object_key.startswith("/")
        or any(part in {"", ".", ".."} for part in asset.private_object_key.split("/"))
    ):
        raise AdvertisingMediaDeliveryError("Media not found.")
    try:
        client = client or _build_s3_client()
        if not verify_general_media_storage(client=client).get("ready"):
            raise AdvertisingMediaDeliveryError("Media not found.")
        bucket = settings.ETG_MEDIA_STORAGE_BUCKET
        head = client.head_object(Bucket=bucket, Key=asset.private_object_key)
        etag = head.get("ETag")
        metadata = head.get("Metadata") or {}
        if (
            not etag
            or head.get("ContentLength") != asset.file_size_bytes
            or metadata.get("sha256", "").lower() != asset.sha256_checksum.lower()
            or metadata.get("detected-content-type", "") != asset.content_type
        ):
            raise AdvertisingMediaDeliveryError("Media not found.")
        byte_range = _parse_single_byte_range(range_header, asset.file_size_bytes)
        if range_header and slot != "video_file":
            raise AdvertisingMediaRangeNotSatisfiable(asset.file_size_bytes)
        get_args = {"Bucket": bucket, "Key": asset.private_object_key, "IfMatch": etag}
        if byte_range:
            get_args["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        result = client.get_object(**get_args)
        body = result["Body"]
        GeneralMediaPublicAccessEvent.objects.create(
            asset=asset, creative_type=creative_type,
            creative_id=creative.pk, slot=slot,
        )
        return asset, body, byte_range
    except AdvertisingMediaDeliveryError:
        raise
    except Exception as exc:
        raise AdvertisingMediaDeliveryError("Media not found.") from exc
