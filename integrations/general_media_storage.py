"""Private S3-compatible quarantine storage for general ETG media.

No public URL or download operation is provided by this module.
"""
import hashlib
import tempfile
import uuid
from urllib.parse import urlparse

from django.conf import settings

from .models import GeneralMediaAsset


class GeneralMediaStorageError(Exception):
    """The private media storage path is disabled or unsafe."""


_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
_VIDEO_TYPES = {"video/mp4", "video/webm"}


def detect_media_content_type(prefix):
    if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if prefix.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(prefix) >= 12 and prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return "image/webp"
    if len(prefix) >= 12 and prefix[4:8] == b"ftyp":
        return "video/mp4"
    if prefix.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if prefix.startswith(b"%PDF-"):
        return "application/pdf"
    raise GeneralMediaStorageError("The uploaded file signature is not an approved media type.")


def _configuration():
    enabled = bool(getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False))
    bucket = getattr(settings, "ETG_MEDIA_STORAGE_BUCKET", "")
    region = getattr(settings, "ETG_MEDIA_STORAGE_REGION", "")
    endpoint = getattr(settings, "ETG_MEDIA_STORAGE_ENDPOINT_URL", "")
    parsed = urlparse(endpoint) if endpoint else None
    endpoint_valid = not endpoint or bool(
        parsed.scheme == "https" and parsed.hostname
        and not parsed.username and not parsed.password
        and not parsed.query and not parsed.fragment
    )
    credentials_valid = bool(
        getattr(settings, "ETG_MEDIA_STORAGE_ACCESS_KEY_ID", "")
    ) == bool(getattr(settings, "ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY", ""))
    return {
        "enabled": enabled,
        "configured": bool(enabled and bucket and region and endpoint_valid and credentials_valid),
        "bucket": bucket,
        "region": region,
        "endpoint": endpoint,
        "endpoint_valid": endpoint_valid,
        "credentials_valid": credentials_valid,
    }


def _build_s3_client():
    import boto3

    config = _configuration()
    if not config["configured"]:
        raise GeneralMediaStorageError("Private general-media storage is not fully configured.")
    kwargs = {"region_name": config["region"]}
    if config["endpoint"]:
        kwargs["endpoint_url"] = config["endpoint"]
    access = settings.ETG_MEDIA_STORAGE_ACCESS_KEY_ID
    secret = settings.ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY
    if access and secret:
        kwargs.update(aws_access_key_id=access, aws_secret_access_key=secret)
    return boto3.client("s3", **kwargs)


def verify_general_media_storage(*, client=None):
    """Verify bucket reachability, public-access blocks, ownership and encryption."""
    config = _configuration()
    public_config = {
        "enabled": config["enabled"],
        "configured": config["configured"],
        "bucket_configured": bool(config["bucket"]),
        "region_configured": bool(config["region"]),
        "endpoint_valid": config["endpoint_valid"],
        "credentials_valid": config["credentials_valid"],
    }
    checks = {
        "bucket_reachable": False,
        "public_access_block": False,
        "bucket_owner_enforced": False,
        "encryption_at_rest": False,
    }
    if not config["configured"]:
        return {**public_config, "ready": False, "checks": checks}
    try:
        client = client or _build_s3_client()
        client.head_bucket(Bucket=config["bucket"])
        checks["bucket_reachable"] = True
        block = client.get_public_access_block(Bucket=config["bucket"])["PublicAccessBlockConfiguration"]
        checks["public_access_block"] = all(
            block.get(key) is True for key in (
                "BlockPublicAcls", "IgnorePublicAcls",
                "BlockPublicPolicy", "RestrictPublicBuckets",
            )
        )
        rules = client.get_bucket_ownership_controls(Bucket=config["bucket"])["OwnershipControls"]["Rules"]
        checks["bucket_owner_enforced"] = any(
            item.get("ObjectOwnership") == "BucketOwnerEnforced" for item in rules
        )
        rules = client.get_bucket_encryption(Bucket=config["bucket"])["ServerSideEncryptionConfiguration"]["Rules"]
        algorithms = {
            item.get("ApplyServerSideEncryptionByDefault", {}).get("SSEAlgorithm")
            for item in rules
        }
        checks["encryption_at_rest"] = bool(algorithms.intersection({"AES256", "aws:kms"}))
    except Exception:
        # Do not expose provider errors, account metadata or private endpoint details.
        return {**public_config, "ready": False, "checks": checks}
    return {**public_config, "ready": all(checks.values()), "checks": checks}


def store_quarantined_general_media_upload(
    uploaded_file, *, asset_type, owner=None, created_by=None,
    parent_type="", parent_id=None, client=None,
):
    """Stream an allow-listed media file into a verified private quarantine bucket."""
    if asset_type not in GeneralMediaAsset.AssetType.values or asset_type == GeneralMediaAsset.AssetType.OTHER:
        raise GeneralMediaStorageError("The requested media category is not enabled for upload.")
    if not settings.ETG_MEDIA_STORAGE_ENABLED:
        raise GeneralMediaStorageError("General-media private storage is disabled.")
    if asset_type == GeneralMediaAsset.AssetType.SELLER_EVIDENCE:
        allowed = _IMAGE_TYPES | {"application/pdf"}
        max_bytes = int(getattr(settings, "ETG_SELLER_EVIDENCE_MAX_BYTES", 10 * 1024 * 1024))
    else:
        allowed = _VIDEO_TYPES if asset_type == GeneralMediaAsset.AssetType.AD_VIDEO else _IMAGE_TYPES
        max_bytes = (
            int(getattr(settings, "ETG_MEDIA_VIDEO_MAX_BYTES", 100 * 1024 * 1024))
            if asset_type == GeneralMediaAsset.AssetType.AD_VIDEO
            else int(getattr(settings, "ETG_MEDIA_IMAGE_MAX_BYTES", 5 * 1024 * 1024))
        )
    if max_bytes < 1:
        raise GeneralMediaStorageError("The configured media upload limit is invalid.")
    declared_size = getattr(uploaded_file, "size", None)
    if declared_size is not None and (declared_size < 1 or declared_size > max_bytes):
        raise GeneralMediaStorageError("The media file is empty or exceeds its upload limit.")

    digest = hashlib.sha256()
    total = 0
    prefix = b""
    with tempfile.SpooledTemporaryFile(max_size=2 * 1024 * 1024, mode="w+b") as stream:
        for chunk in uploaded_file.chunks():
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise GeneralMediaStorageError("The media file exceeds its upload limit.")
            if len(prefix) < 16:
                prefix += chunk[:16 - len(prefix)]
            digest.update(chunk)
            stream.write(chunk)
        if total < 1:
            raise GeneralMediaStorageError("The media file is empty.")
        detected = detect_media_content_type(prefix)
        if detected not in allowed:
            raise GeneralMediaStorageError("The media signature does not match the selected media category.")
        try:
            client = client or _build_s3_client()
        except Exception as exc:
            raise GeneralMediaStorageError("Private media storage is not available.") from exc
        verification = verify_general_media_storage(client=client)
        if not verification.get("ready"):
            raise GeneralMediaStorageError("Private media storage did not pass its security checks.")

        checksum = digest.hexdigest()
        key = f"media-quarantine/{uuid.uuid4().hex}"
        stream.seek(0)
        try:
            client.put_object(
                Bucket=settings.ETG_MEDIA_STORAGE_BUCKET,
                Key=key,
                Body=stream,
                ContentLength=total,
                ContentType="application/octet-stream",
                ContentDisposition="attachment",
                Metadata={"sha256": checksum, "detected-content-type": detected},
            )
        except Exception as exc:
            raise GeneralMediaStorageError("The private media quarantine upload failed.") from exc

    try:
        return GeneralMediaAsset.objects.create(
            asset_type=asset_type,
            storage_backend="s3-media-quarantine",
            private_object_key=key,
            sha256_checksum=checksum,
            content_type=detected,
            file_size_bytes=total,
            processing_status=GeneralMediaAsset.ProcessingStatus.QUEUED,
            moderation_status=GeneralMediaAsset.ModerationStatus.PENDING,
            owner=owner,
            created_by=created_by,
            parent_type=(parent_type or "")[:64],
            parent_id=parent_id,
        )
    except Exception as exc:
        try:
            client.delete_object(Bucket=settings.ETG_MEDIA_STORAGE_BUCKET, Key=key)
        except Exception:
            pass
        raise GeneralMediaStorageError("The quarantine record could not be saved; upload was not accepted.") from exc
