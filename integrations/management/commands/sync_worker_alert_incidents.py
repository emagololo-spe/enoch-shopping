"""Convert worker ERROR/stale heartbeats into deduplicated incidents."""
import hashlib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError
from django.utils import timezone

from integrations.models import ETGOperationalIncident, ETGWorkerHeartbeat
from integrations.operational_incidents import create_operational_incident


def sync_worker_alert_incidents(*, now=None, dry_run=False):
    """Create at most one incident per worker process instance; never auto-resolve."""
    now = now or timezone.now()
    stale_seconds = max(30, int(getattr(settings, "ETG_WORKER_HEARTBEAT_STALE_SECONDS", 180)))
    cutoff = now - timedelta(seconds=stale_seconds)
    supervisor = get_user_model().objects.filter(
        is_active=True, is_staff=True,
        groups__name__in=(
            "ETG:DIVISION:infrastructure:supervisor",
            "ETG:DIVISION:infrastructure:owner",
            "ETG:GROUP:ADMIN",
        ),
    ).distinct().order_by("pk").first()
    if supervisor is None:
        return {"created": 0, "skipped": 0, "reason": "no_active_infrastructure_supervisor"}

    created = 0
    skipped = 0
    heartbeats = ETGWorkerHeartbeat.objects.filter(
        status__in=(ETGWorkerHeartbeat.Status.ERROR, ETGWorkerHeartbeat.Status.RUNNING),
    ).order_by("worker_name", "instance_id")
    for heartbeat in heartbeats.iterator():
        is_stale = (
            heartbeat.status == ETGWorkerHeartbeat.Status.RUNNING
            and heartbeat.last_seen_at < cutoff
        )
        if heartbeat.status != ETGWorkerHeartbeat.Status.ERROR and not is_stale:
            continue
        fingerprint = hashlib.sha256(
            f"{heartbeat.worker_name}:{heartbeat.instance_id}".encode("utf-8")
        ).hexdigest()
        source_key = fingerprint
        if ETGOperationalIncident.objects.filter(source_key=source_key).exists():
            skipped += 1
            continue
        if dry_run:
            created += 1  # In dry-run mode this is the eligible count only.
            continue
        error = heartbeat.status == ETGWorkerHeartbeat.Status.ERROR
        severity = (
            ETGOperationalIncident.Severity.HIGH if error
            else ETGOperationalIncident.Severity.MEDIUM
        )
        title = (
            f"Background worker failed: {heartbeat.worker_name}"
            if error else f"Background worker heartbeat stale: {heartbeat.worker_name}"
        )[:160]
        summary = (
            f"Worker {heartbeat.worker_name} reported an unexpected process error."
            if error else
            f"Worker {heartbeat.worker_name} has not refreshed its heartbeat within "
            f"the configured {stale_seconds}-second freshness window."
        )
        try:
            create_operational_incident(
                actor=supervisor, title=title, summary=summary,
                source="worker-heartbeat", severity=severity, source_key=source_key,
            )
            created += 1
        except IntegrityError:
            # A concurrent runner already recorded this worker process instance.
            skipped += 1
    return {"created": created, "skipped": skipped, "reason": ""}


class Command(BaseCommand):
    help = "Create deduplicated operational incidents from failed or stale worker heartbeats."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report eligible worker alerts without creating incidents.",
        )

    def handle(self, *args, **options):
        result = sync_worker_alert_incidents(dry_run=options["dry_run"])
        if result["reason"]:
            raise CommandError(
                "Worker alert sync could not run: " + result["reason"]
            )
        if options["dry_run"]:
            self.stdout.write(
                self.style.WARNING(
                    "Dry run only. Eligible alerts: "
                    f"{result['created']}; already recorded or skipped: "
                    f"{result['skipped']}. No incidents were created."
                )
            )
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Worker alert sync complete: {result['created']} created, "
                f"{result['skipped']} already recorded or skipped."
            )
        )
