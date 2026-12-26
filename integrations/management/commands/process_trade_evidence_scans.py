"""Queue consumer for quarantined ETG trade evidence malware scans.

Run as a private background worker:
    python manage.py process_trade_evidence_scans

No HTTP endpoint is exposed. The command refuses to start unless storage and
ClamAV are explicitly enabled and private bucket controls pass verification.
"""
import signal
import time
import uuid

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from datetime import timedelta

from integrations.clamav_scanner import ClamAVScanner, MalwareScanError
from integrations.models import TradeEvidenceRecord
from integrations.private_storage import _build_s3_client, verify_private_trade_storage
from integrations.trade_scanning import record_trusted_scan_result
from integrations.worker_heartbeat import record_worker_heartbeat


class Command(BaseCommand):
    help = "Scan quarantined trade evidence using a private ClamAV daemon."

    def handle(self, *args, **options):
        if not settings.ETG_TRADE_SCAN_ENABLED:
            raise CommandError("ETG_TRADE_SCAN_ENABLED must be true before starting the scanner worker.")
        if not settings.ETG_TRADE_STORAGE_ENABLED:
            raise CommandError("Private trade storage must be enabled before starting the scanner worker.")
        try:
            scanner = ClamAVScanner(
                host=settings.ETG_TRADE_SCAN_CLAMAV_HOST,
                port=settings.ETG_TRADE_SCAN_CLAMAV_PORT,
                timeout=settings.ETG_TRADE_SCAN_TIMEOUT_SECONDS,
                max_bytes=settings.ETG_TRADE_SCAN_MAX_BYTES,
            )
        except MalwareScanError as exc:
            raise CommandError(str(exc)) from exc

        scanner.ping()
        verification = verify_private_trade_storage()
        if not verification.get("ready"):
            raise CommandError("Private trade bucket controls have not passed verification.")
        storage = _build_s3_client()
        stopping = {"requested": False}
        worker_instance_id = uuid.uuid4().hex
        worker_started_at = timezone.now()
        record_worker_heartbeat(
            worker_name="trade-evidence-scan", instance_id=worker_instance_id,
            started_at=worker_started_at, status="running",
        )

        def request_stop(signum, frame):
            stopping["requested"] = True

        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)
        self.stdout.write(self.style.SUCCESS("ETG trade evidence scanner worker started."))

        try:
            while not stopping["requested"]:
                record_worker_heartbeat(
                    worker_name="trade-evidence-scan", instance_id=worker_instance_id,
                    started_at=worker_started_at, status="running",
                )
                self._requeue_stale_scans()
                evidence_id = self._claim_next()
                if evidence_id is None:
                    time.sleep(max(1, settings.ETG_TRADE_SCAN_POLL_SECONDS))
                    continue
                self._scan_one(evidence_id, scanner, storage)
    
            record_worker_heartbeat(
                worker_name="trade-evidence-scan", instance_id=worker_instance_id,
                started_at=worker_started_at, status="stopped",
            )
            self.stdout.write("ETG trade evidence scanner worker stopped cleanly.")
        except Exception:
            record_worker_heartbeat(
                worker_name="trade-evidence-scan", instance_id=worker_instance_id,
                started_at=worker_started_at, status="error",
            )
            raise

    def _requeue_stale_scans(self):
        cutoff = timezone.now() - timedelta(minutes=10)
        TradeEvidenceRecord.objects.filter(
            scan_status=TradeEvidenceRecord.ScanStatus.SCANNING,
            scan_started_at__lt=cutoff,
        ).update(scan_status=TradeEvidenceRecord.ScanStatus.QUEUED, scan_started_at=None, scanner_name="", scan_reference="", scanned_at=None)

    @transaction.atomic
    def _claim_next(self):
        record = (
            TradeEvidenceRecord.objects.select_for_update(skip_locked=True)
            .filter(scan_status=TradeEvidenceRecord.ScanStatus.QUEUED)
            .order_by("created_at", "pk")
            .first()
        )
        if record is None:
            return None
        record.scan_status = TradeEvidenceRecord.ScanStatus.SCANNING
        record.scan_started_at = timezone.now()
        record.review_status = TradeEvidenceRecord.ReviewStatus.PENDING
        record.reviewed_by = None
        record.reviewed_at = None
        record.scanner_name = ""
        record.scan_reference = ""
        record.scanned_at = None
        record.save(update_fields=("scan_status", "scan_started_at", "review_status", "reviewed_by", "reviewed_at", "scanner_name", "scan_reference", "scanned_at", "updated_at"))
        return record.pk

    def _scan_one(self, evidence_id, scanner, storage):
        record = TradeEvidenceRecord.objects.get(pk=evidence_id)
        reference = uuid.uuid4().hex
        scanner_name = "ClamAV"
        try:
            if record.storage_backend != "s3-quarantine":
                raise MalwareScanError("Evidence is not in the approved quarantine storage backend.")
            if not record.private_object_key.startswith("quarantine/"):
                raise MalwareScanError("Evidence object is outside the quarantine prefix.")
            if not record.sha256_checksum or record.file_size_bytes is None:
                raise MalwareScanError("Evidence checksum and size metadata are required.")
            if record.file_size_bytes > settings.ETG_TRADE_SCAN_MAX_BYTES:
                raise MalwareScanError("Evidence exceeds the configured scan size limit.")

            stored = storage.get_object(
                Bucket=settings.ETG_TRADE_STORAGE_BUCKET,
                Key=record.private_object_key,
            )
            if stored.get("ContentLength") != record.file_size_bytes:
                raise MalwareScanError("Quarantine object size does not match its evidence metadata.")
            result = scanner.scan_stream(stored["Body"])
            if result["size"] != record.file_size_bytes:
                raise MalwareScanError("Scanned byte count does not match evidence metadata.")
            if result["sha256"].lower() != record.sha256_checksum.lower():
                raise MalwareScanError("Quarantine object checksum does not match its evidence metadata.")
            outcome = (
                TradeEvidenceRecord.ScanStatus.CLEAN
                if result["outcome"] == "clean"
                else TradeEvidenceRecord.ScanStatus.INFECTED
            )
        except Exception:
            outcome = TradeEvidenceRecord.ScanStatus.ERROR
        finally:
            body = locals().get("stored", {}).get("Body")
            if body is not None:
                try:
                    body.close()
                except Exception:
                    pass

        record_trusted_scan_result(
            record,
            outcome=outcome,
            scanner_name=scanner_name,
            scan_reference=reference,
        )
        self.stdout.write(f"Evidence {evidence_id}: scan result {outcome}.")
