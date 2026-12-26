"""Promote clean, staff-accepted trade evidence into private approved storage."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integrations.models import TradeEvidenceRecord
from integrations.private_storage import _build_s3_client, verify_private_trade_storage
from integrations.trade_promotion import (
    TradeEvidencePromotionError,
    promote_clean_trade_evidence,
)


class Command(BaseCommand):
    help = "Promote clean and staff-accepted evidence from quarantine to approved private storage."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        if not settings.ETG_TRADE_STORAGE_ENABLED:
            raise CommandError("Private trade storage must be enabled before promotion.")
        if not settings.ETG_TRADE_STORAGE_BUCKET:
            raise CommandError("ETG_TRADE_STORAGE_BUCKET must be configured.")
        limit = options["limit"]
        if limit < 1 or limit > 500:
            raise CommandError("--limit must be between 1 and 500.")
        client = _build_s3_client()
        if not verify_private_trade_storage(client=client).get("ready"):
            raise CommandError("Private trade bucket controls have not passed verification.")

        eligible_ids = list(
            TradeEvidenceRecord.objects.filter(
                storage_backend="s3-quarantine",
                private_object_key__startswith="quarantine/",
                scan_status=TradeEvidenceRecord.ScanStatus.CLEAN,
                review_status=TradeEvidenceRecord.ReviewStatus.ACCEPTED,
            ).order_by("created_at", "pk").values_list("pk", flat=True)[:limit]
        )
        promoted = 0
        failed = 0
        for evidence_id in eligible_ids:
            try:
                promote_clean_trade_evidence(evidence_id, client=client)
                promoted += 1
                self.stdout.write(f"Evidence {evidence_id}: promoted to approved private storage.")
            except TradeEvidencePromotionError:
                failed += 1
                self.stderr.write(f"Evidence {evidence_id}: promotion failed; record retained.")
        self.stdout.write(
            f"Promotion run complete: eligible={len(eligible_ids)} promoted={promoted} failed={failed}."
        )
