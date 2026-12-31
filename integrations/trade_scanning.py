"""Internal malware-scan result state transitions for ETG trade evidence.

No file upload, scanner network call or user-controlled scan result endpoint is
implemented here. Only a future trusted scanner adapter should call this API.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import TradeEvidenceRecord, TradeEvidenceScanEvent


ALLOWED_OUTCOMES = {
    TradeEvidenceRecord.ScanStatus.CLEAN,
    TradeEvidenceRecord.ScanStatus.INFECTED,
    TradeEvidenceRecord.ScanStatus.ERROR,
}


@transaction.atomic
def record_trusted_scan_result(record, *, outcome, scanner_name, scan_reference):
    if outcome not in ALLOWED_OUTCOMES:
        raise ValidationError("Unsupported malware scan outcome.")
    scanner_name = (scanner_name or "").strip()
    scan_reference = (scan_reference or "").strip()
    if not scanner_name or not scan_reference:
        raise ValidationError("A trusted scanner name and scan reference are required.")
    if len(scanner_name) > 80 or len(scan_reference) > 160:
        raise ValidationError("Scanner metadata exceeds the allowed length.")

    locked = TradeEvidenceRecord.objects.select_for_update().get(pk=record.pk)
    locked.scan_status = outcome
    locked.scanner_name = scanner_name
    locked.scan_reference = scan_reference
    locked.scanned_at = timezone.now()
    locked.scan_started_at = None
    if outcome != TradeEvidenceRecord.ScanStatus.CLEAN:
        locked.review_status = TradeEvidenceRecord.ReviewStatus.PENDING
        locked.reviewed_by = None
        locked.reviewed_at = None
    locked.full_clean()
    locked.save(update_fields=(
        "scan_status", "scanner_name", "scan_reference", "scanned_at",
        "review_status", "reviewed_by", "reviewed_at", "scan_started_at", "updated_at",
    ))
    TradeEvidenceScanEvent.objects.create(
        evidence=locked,
        scanner_name=scanner_name,
        scan_reference=scan_reference,
        outcome=outcome,
        completed_at=locked.scanned_at,
    )
    return locked
