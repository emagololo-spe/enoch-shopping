"""Trusted scan-result transitions for general ETG media.

This service accepts results only from internal scanner code. It is not an
HTTP endpoint and does not upload, publish, or deliver any file.
"""
import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import GeneralMediaAsset, GeneralMediaScanEvent


_ALLOWED_OUTCOMES = {
    GeneralMediaScanEvent.Outcome.CLEAN,
    GeneralMediaScanEvent.Outcome.INFECTED,
    GeneralMediaScanEvent.Outcome.ERROR,
}


@transaction.atomic
def record_trusted_general_media_scan_result(
    asset,
    *,
    outcome,
    scanner_name,
    scan_reference,
    sha256_checksum,
    file_size_bytes,
):
    """Record one result for a currently claimed asset; mismatches fail closed."""
    if outcome not in _ALLOWED_OUTCOMES:
        raise ValidationError("Unsupported general-media scan outcome.")

    scanner_name = (scanner_name or "").strip()
    scan_reference = (scan_reference or "").strip()
    checksum = (sha256_checksum or "").strip().lower()
    if not scanner_name or len(scanner_name) > 80:
        raise ValidationError("A valid trusted scanner name is required.")
    if not scan_reference or len(scan_reference) > 160:
        raise ValidationError("A valid opaque scan reference is required.")
    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise ValidationError("A valid scan SHA-256 checksum is required.")
    try:
        scanned_size = int(file_size_bytes)
    except (TypeError, ValueError) as exc:
        raise ValidationError("A valid scanned byte count is required.") from exc
    if scanned_size < 1:
        raise ValidationError("The scanned file must contain at least one byte.")

    locked = GeneralMediaAsset.objects.select_for_update().get(pk=asset.pk)
    if locked.processing_status != GeneralMediaAsset.ProcessingStatus.SCANNING:
        raise ValidationError("Only a currently claimed media asset can receive a scan result.")

    matches_upload = (
        checksum == locked.sha256_checksum.lower()
        and scanned_size == locked.file_size_bytes
    )
    final_outcome = outcome if matches_upload else GeneralMediaScanEvent.Outcome.ERROR

    status_by_outcome = {
        GeneralMediaScanEvent.Outcome.CLEAN: GeneralMediaAsset.ProcessingStatus.CLEAN,
        GeneralMediaScanEvent.Outcome.INFECTED: GeneralMediaAsset.ProcessingStatus.INFECTED,
        GeneralMediaScanEvent.Outcome.ERROR: GeneralMediaAsset.ProcessingStatus.ERROR,
    }
    completed_at = timezone.now()
    locked.processing_status = status_by_outcome[final_outcome]
    locked.moderation_status = GeneralMediaAsset.ModerationStatus.PENDING
    locked.scanner_name = scanner_name
    locked.scan_reference = scan_reference
    locked.scanned_at = completed_at
    locked.scan_started_at = None
    locked.save(update_fields=(
        "processing_status", "moderation_status", "scanner_name",
        "scan_reference", "scanned_at", "scan_started_at", "updated_at",
    ))

    GeneralMediaScanEvent.objects.create(
        asset=locked,
        scanner_name=scanner_name,
        scan_reference=scan_reference,
        outcome=final_outcome,
        sha256_checksum=checksum,
        file_size_bytes=scanned_size,
        completed_at=completed_at,
    )
    return locked
