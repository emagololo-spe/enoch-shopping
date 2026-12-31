"""Secure quarantine writer for ETG trade evidence.

This module deliberately writes only to a private quarantine prefix. It does not
create public URLs, presigned URLs, download endpoints or clean-object copies.
"""
import hashlib
import tempfile
import uuid

from django.conf import settings

from .private_storage import (
    PrivateTradeStorageError,
    _build_s3_client,
    verify_private_trade_storage,
)


class TradeUploadError(Exception):
    """Raised when an evidence upload is invalid or storage is not safe."""


_SIGNATURES = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)


def _detect_content_type(prefix):
    for signature, content_type in _SIGNATURES:
        if prefix.startswith(signature):
            return content_type
    if len(prefix) >= 12 and prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return "image/webp"
    raise TradeUploadError("Only valid PDF, JPEG, PNG and WebP documents are accepted.")


def store_quarantined_trade_upload(uploaded_file, *, client=None):
    """Stream a bounded, signature-checked upload into a generated quarantine key."""
    if not getattr(settings, "ETG_TRADE_UPLOAD_ENABLED", False):
        raise TradeUploadError("Trade evidence uploads are disabled.")
    if not getattr(settings, "ETG_TRADE_STORAGE_ENABLED", False):
        raise TradeUploadError("Private trade storage is disabled.")
    if not getattr(settings, "ETG_TRADE_SCAN_ENABLED", False):
        raise TradeUploadError("Malware scanning must be enabled before uploads.")
    max_bytes = int(getattr(settings, "ETG_TRADE_UPLOAD_MAX_BYTES", 20 * 1024 * 1024))
    if max_bytes < 1:
        raise TradeUploadError("The configured upload limit is invalid.")
    declared_size = getattr(uploaded_file, "size", None)
    if declared_size is not None and (declared_size < 1 or declared_size > max_bytes):
        raise TradeUploadError("The file is empty or exceeds the upload size limit.")

    digest = hashlib.sha256()
    total = 0
    prefix = b""
    with tempfile.SpooledTemporaryFile(max_size=2 * 1024 * 1024, mode="w+b") as stream:
        for chunk in uploaded_file.chunks():
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise TradeUploadError("The file exceeds the upload size limit.")
            if len(prefix) < 16:
                prefix += chunk[:16 - len(prefix)]
            digest.update(chunk)
            stream.write(chunk)
        if total < 1:
            raise TradeUploadError("The uploaded file is empty.")
        detected_type = _detect_content_type(prefix)
        checksum = digest.hexdigest()
        object_key = f"quarantine/{uuid.uuid4().hex}"
        stream.seek(0)

        try:
            client = client or _build_s3_client()
            verification = verify_private_trade_storage(client=client)
            if not verification.get("ready"):
                raise TradeUploadError("Private storage did not pass its security verification.")
            client.put_object(
                Bucket=settings.ETG_TRADE_STORAGE_BUCKET,
                Key=object_key,
                Body=stream,
                ContentLength=total,
                ContentType="application/octet-stream",
                ContentDisposition="attachment",
                Metadata={"sha256": checksum, "detected-content-type": detected_type},
            )
        except TradeUploadError:
            raise
        except Exception as exc:
            raise TradeUploadError("The private quarantine upload could not be completed.") from exc

    return {
        "storage_backend": "s3-quarantine",
        "private_object_key": object_key,
        "sha256_checksum": checksum,
        "content_type": detected_type,
        "file_size_bytes": total,
    }
