"""Private queue consumer for quarantined general ETG media.

Run only as a dedicated background worker:
    python manage.py process_general_media_scans

This command never serves files or publishes media. Both general-media
storage and malware scanning must be explicitly enabled.
"""
import signal
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from integrations.clamav_scanner import ClamAVScanner, MalwareScanError
from integrations.general_media_scanning import record_trusted_general_media_scan_result
from integrations.general_media_storage import (
    GeneralMediaStorageError,
    _build_s3_client,
    verify_general_media_storage,
)
from integrations.models import GeneralMediaAsset, GeneralMediaScanEvent
from integrations.worker_heartbeat import record_worker_heartbeat


class Command(BaseCommand):
    help = "Scan private general-media quarantine objects using ClamAV."

    def handle(self, *args, **options):
        if not settings.ETG_MEDIA_SCAN_ENABLED:
            raise CommandError("ETG_MEDIA_SCAN_ENABLED must be true before starting this worker.")
        if not settings.ETG_MEDIA_STORAGE_ENABLED:
            raise CommandError("ETG_MEDIA_STORAGE_ENABLED must be true before starting this worker.")
        try:
            scanner = ClamAVScanner(
                host=settings.ETG_MEDIA_SCAN_CLAMAV_HOST,
                port=settings.ETG_MEDIA_SCAN_CLAMAV_PORT,
                timeout=settings.ETG_MEDIA_SCAN_TIMEOUT_SECONDS,
                max_bytes=settings.ETG_MEDIA_SCAN_MAX_BYTES,
            )
            scanner.ping()
            storage = _build_s3_client()
        except (MalwareScanError, GeneralMediaStorageError, Exception) as exc:
            raise CommandError("General-media scanner or private storage health check failed.") from exc

        verification = verify_general_media_storage(client=storage)
        if not verification.get("ready"):
            raise CommandError("General-media private bucket controls have not passed verification.")

        stopping = {"requested": False}
        worker_instance_id = uuid.uuid4().hex
        worker_started_at = timezone.now()
        record_worker_heartbeat(
            worker_name="general-media-scan", instance_id=worker_instance_id,
            started_at=worker_started_at, status="running",
        )

        def request_stop(signum, frame):
            stopping["requested"] = True

        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)
        self.stdout.write(self.style.SUCCESS("ETG general-media scanner worker started."))

        try:
            while not stopping["requested"]:
                record_worker_heartbeat(
                    worker_name="general-media-scan", instance_id=worker_instance_id,
                    started_at=worker_started_at, status="running",
                )
                self._recover_stale_scans()
                asset_id = self._claim_next()
                if asset_id is None:
                    time.sleep(max(1, settings.ETG_MEDIA_SCAN_POLL_SECONDS))
                    continue
                self._scan_one(asset_id, scanner, storage)
    
            record_worker_heartbeat(
                worker_name="general-media-scan", instance_id=worker_instance_id,
                started_at=worker_started_at, status="stopped",
            )
            self.stdout.write("ETG general-media scanner worker stopped cleanly.")
        except Exception:
            record_worker_heartbeat(
                worker_name="general-media-scan", instance_id=worker_instance_id,
                started_at=worker_started_at, status="error",
            )
            raise

    @transaction.atomic
    def _recover_stale_scans(self):
        cutoff = timezone.now() - timedelta(minutes=10)
        stale = list(
            GeneralMediaAsset.objects.select_for_update(skip_locked=True).filter(
                processing_status=GeneralMediaAsset.ProcessingStatus.SCANNING,
                scan_started_at__lt=cutoff,
            ).order_by("pk")[:100]
        )
        for asset in stale:
            asset.scan_started_at = None
            if asset.scan_attempts >= settings.ETG_MEDIA_SCAN_MAX_ATTEMPTS:
                asset.processing_status = GeneralMediaAsset.ProcessingStatus.ERROR
                asset.moderation_status = GeneralMediaAsset.ModerationStatus.PENDING
                asset.scanned_at = timezone.now()
                asset.scanner_name = "ClamAV"
                asset.scan_reference = uuid.uuid4().hex
                asset.save(update_fields=(
                    "processing_status", "moderation_status", "scan_started_at",
                    "scanned_at", "scanner_name", "scan_reference", "updated_at",
                ))
                GeneralMediaScanEvent.objects.create(
                    asset=asset, scanner_name="ClamAV", scan_reference=asset.scan_reference,
                    outcome=GeneralMediaScanEvent.Outcome.ERROR,
                    sha256_checksum=asset.sha256_checksum,
                    file_size_bytes=asset.file_size_bytes,
                    completed_at=asset.scanned_at,
                )
            else:
                asset.processing_status = GeneralMediaAsset.ProcessingStatus.QUEUED
                asset.save(update_fields=("processing_status", "scan_started_at", "updated_at"))

    @transaction.atomic
    def _claim_next(self):
        asset = (
            GeneralMediaAsset.objects.select_for_update(skip_locked=True)
            .filter(processing_status=GeneralMediaAsset.ProcessingStatus.QUEUED)
            .order_by("created_at", "pk").first()
        )
        if asset is None:
            return None
        asset.processing_status = GeneralMediaAsset.ProcessingStatus.SCANNING
        asset.scan_started_at = timezone.now()
        asset.scan_attempts += 1
        asset.save(update_fields=("processing_status", "scan_started_at", "scan_attempts", "updated_at"))
        return asset.pk

    def _scan_one(self, asset_id, scanner, storage):
        asset = GeneralMediaAsset.objects.get(pk=asset_id)
        reference = uuid.uuid4().hex
        scanner_name = "ClamAV"
        scanned_checksum = asset.sha256_checksum
        scanned_size = asset.file_size_bytes
        outcome = GeneralMediaScanEvent.Outcome.ERROR
        body = None
        try:
            if asset.storage_backend != "s3-media-quarantine":
                raise MalwareScanError("Media is not in the approved quarantine storage backend.")
            if not asset.private_object_key.startswith("media-quarantine/"):
                raise MalwareScanError("Media object is outside the private quarantine prefix.")
            if asset.file_size_bytes > settings.ETG_MEDIA_SCAN_MAX_BYTES:
                raise MalwareScanError("Media exceeds the configured malware-scan size limit.")
            stored = storage.get_object(
                Bucket=settings.ETG_MEDIA_STORAGE_BUCKET,
                Key=asset.private_object_key,
            )
            body = stored.get("Body")
            if body is None or stored.get("ContentLength") != asset.file_size_bytes:
                raise MalwareScanError("Private media object size does not match its database record.")
            result = scanner.scan_stream(body)
            scanned_checksum = result["sha256"]
            scanned_size = result["size"]
            if scanned_size != asset.file_size_bytes or scanned_checksum.lower() != asset.sha256_checksum.lower():
                raise MalwareScanError("Scanned media checksum or size does not match its database record.")
            outcome = (
                GeneralMediaScanEvent.Outcome.CLEAN
                if result["outcome"] == "clean"
                else GeneralMediaScanEvent.Outcome.INFECTED
            )
        except Exception:
            outcome = GeneralMediaScanEvent.Outcome.ERROR
        finally:
            if body is not None:
                try:
                    body.close()
                except Exception:
                    pass

        record_trusted_general_media_scan_result(
            asset,
            outcome=outcome,
            scanner_name=scanner_name,
            scan_reference=reference,
            sha256_checksum=scanned_checksum,
            file_size_bytes=scanned_size,
        )
        self.stdout.write(f"General media asset {asset_id}: scan result {outcome}.")
