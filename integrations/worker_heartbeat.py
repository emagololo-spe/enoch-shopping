"""Safe worker heartbeat writes for operational visibility."""
from django.db import transaction
from django.utils import timezone

from .models import ETGWorkerHeartbeat


@transaction.atomic
def record_worker_heartbeat(*, worker_name, instance_id, started_at, status=None):
    """Upsert a worker instance heartbeat without storing infrastructure secrets."""
    allowed = {choice for choice, _label in ETGWorkerHeartbeat.Status.choices}
    selected_status = status or ETGWorkerHeartbeat.Status.RUNNING
    if selected_status not in allowed:
        raise ValueError("Unsupported worker heartbeat status.")
    if not worker_name or len(worker_name) > 80 or not instance_id or len(instance_id) > 64:
        raise ValueError("Worker identity is invalid.")
    now = timezone.now()
    heartbeat, _created = ETGWorkerHeartbeat.objects.update_or_create(
        worker_name=worker_name,
        instance_id=instance_id,
        defaults={
            "status": selected_status,
            "started_at": started_at,
            "last_seen_at": now,
        },
    )
    return heartbeat
