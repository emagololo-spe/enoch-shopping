from django.db import transaction
from django.utils import timezone
from .models import IntegrationConnection


@transaction.atomic
def record_successful_connection_check(connection_id, *, verifier):
    """Mark connected only after a real provider adapter reports success."""
    connection = IntegrationConnection.objects.select_for_update().get(pk=connection_id)
    if not callable(verifier) or verifier(connection) is not True:
        connection.status = IntegrationConnection.Status.ERROR
        connection.last_verified_at = None
        connection.save(update_fields=("status", "last_verified_at", "updated_at"))
        return connection
    connection.status = IntegrationConnection.Status.CONNECTED
    connection.last_verified_at = timezone.now()
    connection._verified_by_service = True
    connection.save(update_fields=("status", "last_verified_at", "updated_at"))
    return connection
