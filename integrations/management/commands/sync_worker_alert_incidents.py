"""Convert worker ERROR/stale heartbeats into deduplicated incidents."""
import hashlib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from integrations.models import ETGOperationalIncident, ETGWorkerHeartbeat
from integrations.operational_incidents import create_operational_incident


def sync_worker_alert_incidents(*, now=None):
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
        source_key = f"worker-{fingerprint}"
        if ETGOperationalIncident.objects.filter(source_key=source_key).exists():
            skipped += 1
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
                source="worker-heartbeat", severity=severity,
            )
            # Store the unique fingerprint immediately after creation. The command is
            # intentionally single-runner; the unique database constraint is the final guard.
            incident = ETGOperationalIncident.objects.filter(
                created_by=supervisor, source="worker-heartbeat", source_key__isnull=True,
            ).order_by("-pk").first()
            if incident is not None:
                incident.source_key = source_key
                incident.save(update_fields=("source_key", "updated_at"))
            created += 1
        except Exception:
            # Continue with other workers; the command's output never includes private IDs.
            skipped += 1
    return {"created": created, "skipped": skipped, "reason": ""}


class Command(BaseCommand):
    help = "Create deduplicated operational incidents from failed or stale worker heartbeats."

    def handle(self, *args, **options):
        result = sync_worker_alert_incidents()
        if result["reason"]:
            self.stdout.write(self.style.WARNING(result["reason"]))
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Worker alert sync complete: {result['created']} created, "
                f"{result['skipped']} skipped."
            )
        )
