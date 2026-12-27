"""Fail-closed public delivery for released catalogue product images."""

from django.conf import settings

from integrations.general_media_storage import (
    GeneralMediaStorageError,
    _build_s3_client,
    verify_general_media_storage,
)
from integrations.models import GeneralMediaAsset

from .models import ProductImage


class ProductImageDeliveryError(Exception):
    """A public catalogue image is unavailable or failed its safety checks."""


def open_public_product_image(product_id, image_id, *, client=None):
    """Open a released image only while its product remains publicly active.

    No signed URL or storage key is returned. The caller must close the body.
    """
    image = (
        ProductImage.objects.select_related("product", "asset")
        .filter(
            pk=image_id,
            product_id=product_id,
            product__status="active",
        )
        .first()
    )
    if image is None:
        raise ProductImageDeliveryError("Product image not found.")

    asset = image.asset
    if (
        asset.asset_type != GeneralMediaAsset.AssetType.PRODUCT_IMAGE
        or asset.parent_type != "catalog_product"
        or asset.parent_id != image.product_id
        or asset.processing_status != GeneralMediaAsset.ProcessingStatus.RELEASED
        or asset.moderation_status != GeneralMediaAsset.ModerationStatus.APPROVED
        or not asset.scanned_at
        or not asset.moderation_reviewed_at
        or not asset.released_at
        or asset.content_type not in {"image/jpeg", "image/png", "image/webp"}
        or asset.storage_backend != "s3-media-quarantine"
        or not asset.private_object_key.startswith("media-quarantine/")
        or asset.private_object_key.startswith("/")
        or ".." in asset.private_object_key.split("/")
        or asset.file_size_bytes < 1
        or len(asset.sha256_checksum or "") != 64
    ):
        raise ProductImageDeliveryError("Product image has not passed all publication checks.")

    try:
        client = client or _build_s3_client()
        verification = verify_general_media_storage(client=client)
        if not verification.get("ready"):
            raise ProductImageDeliveryError("Private media storage is not ready.")
        bucket = settings.ETG_MEDIA_STORAGE_BUCKET
        head = client.head_object(Bucket=bucket, Key=asset.private_object_key)
        metadata = head.get("Metadata") or {}
        if (
            head.get("ContentLength") != asset.file_size_bytes
            or metadata.get("sha256", "").lower() != asset.sha256_checksum.lower()
        ):
            raise ProductImageDeliveryError("Product image integrity verification failed.")
        result = client.get_object(
            Bucket=bucket,
            Key=asset.private_object_key,
            IfMatch=head.get("ETag"),
        )
        return asset, result["Body"]
    except ProductImageDeliveryError:
        raise
    except Exception as exc:
        raise ProductImageDeliveryError("Secure product image delivery failed.") from exc
