"""Fail-closed retrieval service for released general media."""
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError

from .general_media_storage import (
    GeneralMediaStorageError, _build_s3_client, verify_general_media_storage,
)
from .models import GeneralMediaAccessEvent, GeneralMediaAsset


class GeneralMediaRetrievalError(Exception):
    """Private general-media retrieval could not be completed safely."""


def open_released_general_media_asset(asset_id, *, actor, client=None):
    """Return a verified private object stream only to its owner or ETG staff.

    This function never creates a signed URL. Callers must close the returned
    body after streaming. Only RELEASED assets can pass this gate.
    """
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authentication is required to retrieve media.")
    asset = GeneralMediaAsset.objects.select_related("owner").filter(pk=asset_id).first()
    if asset is None:
        raise GeneralMediaRetrievalError("Media asset was not found.")
    from users.access_control import has_division_access
    if asset.owner_id != actor.pk and not has_division_access(actor, "media", "supervisor"):
        raise PermissionDenied("Only the asset owner or an authorised ETG Media supervisor may retrieve this media.")
    if (
        asset.processing_status != GeneralMediaAsset.ProcessingStatus.RELEASED
        or asset.moderation_status != GeneralMediaAsset.ModerationStatus.APPROVED
        or not asset.scanned_at
        or not asset.moderation_reviewed_at
        or not asset.released_at
    ):
        raise PermissionDenied("This media has not completed the scan, moderation and release gates.")
    if (
        asset.storage_backend != "s3-media-quarantine"
        or not asset.private_object_key.startswith("media-quarantine/")
        or asset.private_object_key.startswith("/")
        or ".." in asset.private_object_key.split("/")
    ):
        raise GeneralMediaRetrievalError("The media storage reference is invalid.")

    try:
        client = client or _build_s3_client()
        verification = verify_general_media_storage(client=client)
        if not verification.get("ready"):
            raise GeneralMediaRetrievalError("Private media storage did not pass its security checks.")
        bucket = settings.ETG_MEDIA_STORAGE_BUCKET
        head = client.head_object(Bucket=bucket, Key=asset.private_object_key)
        metadata = head.get("Metadata") or {}
        if (
            head.get("ContentLength") != asset.file_size_bytes
            or metadata.get("sha256", "").lower() != asset.sha256_checksum.lower()
        ):
            raise GeneralMediaRetrievalError("Media integrity verification failed.")
        result = client.get_object(
            Bucket=bucket, Key=asset.private_object_key, IfMatch=head.get("ETag"),
        )
        body = result["Body"]
        GeneralMediaAccessEvent.objects.create(
            asset=asset, accessed_by=actor, delivery_method="authenticated_stream",
        )
        return asset, body
    except (PermissionDenied, GeneralMediaRetrievalError):
        raise
    except Exception as exc:
        raise GeneralMediaRetrievalError("Secure media retrieval failed.") from exc
