"""Report or delete expired ETG trade evidence after superuser authorisation.

The command is report-only by default. Deletion requires --delete, a superuser
identity, and a documented reason. Legal holds and unresolved evidence are retained.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from integrations.models import TradeEvidenceDeletionApproval, TradeEvidenceDeletionEvent, TradeEvidenceRecord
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
        parser.add_argument("--approval-id", type=int, default=None, help="Single-use approval created by a superuser in Django Admin.")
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
            self.stdout.write("Deletion requires --delete and a single-use approval created by a superuser in Django Admin.")
            return

        approval_id = options["approval_id"]
        if not approval_id:
            raise CommandError("--delete requires --approval-id for a single-use superuser approval.")
        try:
            approval = TradeEvidenceDeletionApproval.objects.select_related("evidence", "approved_by").get(pk=approval_id)
        except TradeEvidenceDeletionApproval.DoesNotExist as exc:
            raise CommandError("The deletion approval does not exist.") from exc
        if approval.used_at is not None or not approval.approved_by.is_active or not approval.approved_by.is_superuser:
            raise CommandError("The deletion approval is already used or its approver is no longer authorised.")
        reason = approval.reason
        records = list(eligible_expired_evidence().filter(pk=approval.evidence_id)[:1])
        if not records:
            raise CommandError("The approved evidence is no longer eligible; no deletion was attempted.")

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
                locked_approval = TradeEvidenceDeletionApproval.objects.select_for_update().get(pk=approval.pk)
                if locked_approval.used_at is not None or locked_approval.evidence_id != locked.pk:
                    raise CommandError("The deletion approval has already been consumed or does not match this record.")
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
                locked_approval.used_at = timezone.now()
                locked_approval.save(update_fields=("used_at",))
                TradeEvidenceDeletionEvent.objects.create(
                    evidence=locked, action=TradeEvidenceDeletionEvent.Action.REQUESTED,
                    object_key=key, sha256_checksum=locked.sha256_checksum,
                    approved_by=locked_approval.approved_by, reason=reason,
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
                        approved_by=approval.approved_by, reason=reason,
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
