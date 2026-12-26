"""Safely reconcile orphaned objects in ETG's private trade quarantine.

The command is report-only by default. Deletion requires --delete and an age
threshold; objects referenced by any evidence record are never removed.
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from integrations.models import TradeEvidenceRecord
from integrations.private_storage import _build_s3_client, verify_private_trade_storage


QUARANTINE_PREFIX = "quarantine/"


def reconcile_quarantine_objects(*, client, delete=False, older_than_hours=24, now=None):
    """List old unreferenced quarantine objects and optionally delete them."""
    if older_than_hours < 1 or older_than_hours > 8760:
        raise ValueError("older_than_hours must be between 1 and 8760.")
    now = now or timezone.now()
    cutoff = now - timedelta(hours=older_than_hours)
    known_keys = set(
        TradeEvidenceRecord.objects.filter(
            storage_backend="s3-quarantine",
            private_object_key__startswith=QUARANTINE_PREFIX,
        ).values_list("private_object_key", flat=True)
    )

    paginator = client.get_paginator("list_objects_v2")
    report = {
        "listed": 0,
        "referenced": 0,
        "too_new": 0,
        "orphans": 0,
        "deleted": 0,
        "orphan_keys": [],
    }
    for page in paginator.paginate(
        Bucket=settings.ETG_TRADE_STORAGE_BUCKET,
        Prefix=QUARANTINE_PREFIX,
    ):
        for item in page.get("Contents", []):
            key = item.get("Key", "")
            if not key.startswith(QUARANTINE_PREFIX) or key == QUARANTINE_PREFIX:
                continue
            report["listed"] += 1
            if key in known_keys:
                report["referenced"] += 1
                continue
            modified = item.get("LastModified")
            if modified is None or modified > cutoff:
                report["too_new"] += 1
                continue
            report["orphans"] += 1
            report["orphan_keys"].append(key)
            if delete:
                client.delete_object(
                    Bucket=settings.ETG_TRADE_STORAGE_BUCKET,
                    Key=key,
                )
                report["deleted"] += 1
    return report


class Command(BaseCommand):
    help = "Report or explicitly delete old unreferenced ETG trade quarantine objects."

    def add_arguments(self, parser):
        parser.add_argument(
            "--delete",
            action="store_true",
            help="Actually delete old orphan objects. Without this flag, report only.",
        )
        parser.add_argument(
            "--older-than-hours",
            type=int,
            default=24,
            help="Minimum object age before it qualifies as an orphan (default: 24; range: 1-8760).",
        )

    def handle(self, *args, **options):
        if not settings.ETG_TRADE_STORAGE_ENABLED:
            raise CommandError("Private trade storage must be enabled before reconciliation.")
        if not settings.ETG_TRADE_STORAGE_BUCKET:
            raise CommandError("ETG_TRADE_STORAGE_BUCKET must be configured.")
        try:
            verification = verify_private_trade_storage()
        except Exception as exc:
            raise CommandError("Private trade storage verification failed.") from exc
        if not verification.get("ready"):
            raise CommandError("Private trade bucket controls have not passed verification.")
        try:
            client = _build_s3_client()
            report = reconcile_quarantine_objects(
                client=client,
                delete=options["delete"],
                older_than_hours=options["older_than_hours"],
            )
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        except Exception as exc:
            raise CommandError("Quarantine reconciliation failed; no success is reported.") from exc

        mode = "DELETION" if options["delete"] else "DRY RUN"
        self.stdout.write(
            f"{mode}: listed={report['listed']} referenced={report['referenced']} "
            f"too_new={report['too_new']} orphaned={report['orphans']} "
            f"deleted={report['deleted']}."
        )
        if report["orphan_keys"]:
            for key in report["orphan_keys"]:
                self.stdout.write(f"{'DELETED' if options['delete'] else 'WOULD DELETE'}: {key}")
        if not options["delete"]:
            self.stdout.write("No objects were deleted. Re-run with --delete only after reviewing this report.")
