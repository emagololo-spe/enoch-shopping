"""Report or delete expired ETG trade evidence after superuser authorisation.

The command is report-only by default. Deletion requires --delete, a superuser
identity, and a documented reason. Legal holds and unresolved evidence are retained.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from integrations.models import TradeEvidenceDeletionEvent, TradeEvidenceRecord
from integrations.private_storage import _build_s3_client, verify_private_trade_storage


def eligible_expired_evidence(*, today=None):
    today = today or timezone.localdate()
    return TradeEvidenceRecord.objects.filter(
        storage_backend="s3-approved",
        private_object_key__startswith="approved/",
        scan_status=TradeEvidenceRecord.ScanStatus.CLEAN,
        review_status=TradeEvidenceRecord.ReviewStatus.ACCEPTED,
        retention_until__isnull=False,
        retention_until__lte=today,
        legal_hold=False,
        storage_deletion_status__in=("active", "failed"),
        storage_deleted_at__isnull=True,
    ).order_by("retention_until", "pk")


class Command(BaseCommand):
    help = "Report or delete expired, approved ETG trade evidence held in private storage."

    def add_arguments(self, parser):
        parser.add_argument("--delete", action="store_true", help="Perform deletion; default is report-only.")
        parser.add_argument("--approved-by", default="", help="Username of the authorising ETG superuser.")
        parser.add_argument("--reason", default="", help="Required business reason for deletion (max 500 chars).")
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        if not settings.ETG_TRADE_STORAGE_ENABLED or not settings.ETG_TRADE_STORAGE_BUCKET:
            raise CommandError("Private trade storage must be enabled and configured.")
        if options["limit"] < 1 or options["limit"] > 500:
            raise CommandError("--limit must be between 1 and 500.")

        queryset = eligible_expired_evidence()[:options["limit"]]
        records = list(queryset)
        if not options["delete"]:
            self.stdout.write(f"DRY RUN: {len(records)} expired evidence record(s) eligible; no objects deleted.")
            for record in records:
                self.stdout.write(
                    f"WOULD DELETE evidence={record.pk} retention_until={record.retention_until} "
                    f"key={record.private_object_key} legal_hold={record.legal_hold}"
                )
            self.stdout.write("Deletion requires --delete, a superuser approver and a reason.")
            return

        username = options["approved_by"].strip()
        reason = options["reason"].strip()
        if not username or not reason or len(reason) > 500:
            raise CommandError("--delete requires --approved-by and a reason of 1–500 characters.")
        User = get_user_model()
        try:
            approver = User.objects.get(username=username, is_active=True, is_superuser=True)
        except User.DoesNotExist as exc:
            raise CommandError("--approved-by must identify an active superuser.") from exc

        try:
            client = _build_s3_client()
            verification = verify_private_trade_storage(client=client)
        except Exception as exc:
            raise CommandError("Private storage verification failed; no deletion was attempted.") from exc
        if not verification.get("ready"):
            raise CommandError("Private bucket controls have not passed verification; no deletion was attempted.")

        deleted = failed = 0
        for record in records:
            key = record.private_object_key
            with transaction.atomic():
                locked = TradeEvidenceRecord.objects.select_for_update().get(pk=record.pk)
                # Recheck eligibility under lock immediately before authorising deletion.
                if (
                    locked.legal_hold or locked.retention_until is None
                    or locked.retention_until > timezone.localdate()
                    or locked.review_status != TradeEvidenceRecord.ReviewStatus.ACCEPTED
                    or locked.scan_status != TradeEvidenceRecord.ScanStatus.CLEAN
                    or locked.storage_backend != "s3-approved"
                    or locked.private_object_key != key
                    or not locked.private_object_key.startswith("approved/")
                    or locked.storage_deleted_at is not None
                ):
                    self.stdout.write(f"RETAINED evidence={locked.pk}: eligibility changed.")
                    continue
                TradeEvidenceDeletionEvent.objects.create(
                    evidence=locked, action=TradeEvidenceDeletionEvent.Action.REQUESTED,
                    object_key=key, sha256_checksum=locked.sha256_checksum,
                    approved_by=approver, reason=reason,
                )
            try:
                result = client.delete_object(Bucket=settings.ETG_TRADE_STORAGE_BUCKET, Key=key)
                status = result.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if status is not None and status >= 300:
                    raise RuntimeError("Object storage did not confirm deletion.")
                with transaction.atomic():
                    locked = TradeEvidenceRecord.objects.select_for_update().get(pk=record.pk)
                    locked.storage_deletion_status = "deleted"
                    locked.storage_deleted_at = timezone.now()
                    locked.save(update_fields=("storage_deletion_status", "storage_deleted_at", "updated_at"))
                    TradeEvidenceDeletionEvent.objects.create(
                        evidence=locked, action=TradeEvidenceDeletionEvent.Action.DELETED,
                        object_key=key, sha256_checksum=locked.sha256_checksum,
                        approved_by=approver, reason=reason,
                    )
                deleted += 1
                self.stdout.write(f"DELETED evidence={record.pk}; metadata and audit history retained.")
            except Exception:
                TradeEvidenceRecord.objects.filter(pk=record.pk).update(storage_deletion_status="failed")
                TradeEvidenceDeletionEvent.objects.create(
                    evidence=record, action=TradeEvidenceDeletionEvent.Action.FAILED,
                    object_key=key, sha256_checksum=record.sha256_checksum,
                    approved_by=approver, reason=reason,
                    detail="Storage provider did not confirm deletion; retry after investigation.",
                )
                failed += 1
                self.stderr.write(f"FAILED evidence={record.pk}; record retained for retry and investigation.")

        self.stdout.write(f"Deletion run complete: deleted={deleted} failed={failed}.")
