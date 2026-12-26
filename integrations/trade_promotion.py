"""Controlled promotion of clean, staff-accepted trade evidence.

Only a clean scan plus an explicit staff acceptance can move an object from
quarantine/ to the separate approved/ private prefix. No public URL is created.
"""
import re
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import TradeEvidenceRecord
from .private_storage import (
    PrivateTradeStorageError,
    _build_s3_client,
    verify_private_trade_storage,
)


class TradeEvidencePromotionError(Exception):
    """Raised when evidence is not eligible for approved private storage."""


def _delete_quarantine_source(client, bucket, key):
    try:
        client.delete_object(Bucket=bucket, Key=key)
    except Exception:
        # A failed source cleanup is safe: the DB now points to the verified
        # approved copy, and the quarantine reconciler can later find the orphan.
        return False
    return True


def promote_clean_trade_evidence(evidence_id, *, client=None):
    """Promote one clean and staff-accepted record, atomically switching its DB pointer."""
    if not getattr(settings, "ETG_TRADE_STORAGE_ENABLED", False):
        raise TradeEvidencePromotionError("Private trade storage is disabled.")
    client = client or _build_s3_client()
    verification = verify_private_trade_storage(client=client)
    if not verification.get("ready"):
        raise TradeEvidencePromotionError("Private trade bucket controls are not verified.")

    bucket = settings.ETG_TRADE_STORAGE_BUCKET
    destination_key = None
    try:
        with transaction.atomic():
            record = TradeEvidenceRecord.objects.select_for_update().get(pk=evidence_id)
            if (
                record.scan_status != TradeEvidenceRecord.ScanStatus.CLEAN
                or record.review_status != TradeEvidenceRecord.ReviewStatus.ACCEPTED
            ):
                raise TradeEvidencePromotionError(
                    "Evidence must have a clean scan and explicit staff acceptance."
                )
            if (
                record.storage_backend != "s3-quarantine"
                or not record.private_object_key.startswith("quarantine/")
                or record.private_object_key == "quarantine/"
            ):
                raise TradeEvidencePromotionError("Evidence is not stored in the quarantine area.")
            if (
                not re.fullmatch(r"[a-fA-F0-9]{64}", record.sha256_checksum or "")
                or not record.file_size_bytes
            ):
                raise TradeEvidencePromotionError("Evidence checksum and size metadata are invalid.")

            source_key = record.private_object_key
            source = client.head_object(Bucket=bucket, Key=source_key)
            source_metadata = source.get("Metadata", {})
            if (
                source.get("ContentLength") != record.file_size_bytes
                or source_metadata.get("sha256", "").lower() != record.sha256_checksum.lower()
            ):
                raise TradeEvidencePromotionError("Quarantine object metadata failed integrity verification.")

            destination_key = f"approved/{uuid.uuid4().hex}"
            client.copy_object(
                Bucket=bucket,
                Key=destination_key,
                CopySource={"Bucket": bucket, "Key": source_key},
                MetadataDirective="REPLACE",
                ContentType="application/octet-stream",
                ContentDisposition="attachment",
                Metadata={
                    "sha256": record.sha256_checksum.lower(),
                    "detected-content-type": record.content_type or "application/octet-stream",
                },
            )
            destination = client.head_object(Bucket=bucket, Key=destination_key)
            destination_metadata = destination.get("Metadata", {})
            if (
                destination.get("ContentLength") != record.file_size_bytes
                or destination_metadata.get("sha256", "").lower() != record.sha256_checksum.lower()
            ):
                raise TradeEvidencePromotionError("Approved copy failed integrity verification.")

            record.storage_backend = "s3-approved"
            record.private_object_key = destination_key
            record.full_clean()
            record.save(update_fields=("storage_backend", "private_object_key", "updated_at"))
            transaction.on_commit(
                lambda: _delete_quarantine_source(client, bucket, source_key)
            )
            return record
    except TradeEvidencePromotionError:
        if destination_key:
            try:
                client.delete_object(Bucket=bucket, Key=destination_key)
            except Exception:
                pass
        raise
    except Exception as exc:
        if destination_key:
            try:
                client.delete_object(Bucket=bucket, Key=destination_key)
            except Exception:
                pass
        raise TradeEvidencePromotionError(
            "Evidence promotion failed; the record was not marked as approved storage."
        ) from exc
