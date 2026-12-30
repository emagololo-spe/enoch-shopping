from django.db import transaction
from django.utils import timezone
from .models import IntegrationConnection


@transaction.atomic
def record_successful_connection_check(connection_id, *, verifier):
    """Mark connected only after a real provider adapter reports success."""
    connection = IntegrationConnection.objects.select_for_update().get(pk=connection_id)
    try:
        verified = callable(verifier) and verifier(connection) is True
    except Exception:
        # Never expose provider exception text, which may contain credentials or payloads.
        verified = False
    if not verified:
        connection.status = IntegrationConnection.Status.ERROR
        connection.last_verified_at = None
        connection.save(update_fields=("status", "last_verified_at", "updated_at"))
        return connection
    connection.status = IntegrationConnection.Status.CONNECTED
    connection.last_verified_at = timezone.now()
    connection._verified_by_service = True
    connection.save(update_fields=("status", "last_verified_at", "updated_at"))
    return connection


HEALTH_ERROR_CODES = {
    "timeout", "provider_unavailable", "authentication_failed",
    "rate_limited", "invalid_response", "signature_invalid",
    "unknown_provider_error",
}


@transaction.atomic
def record_connection_health_result(
    connection_id, *, outcome, source="adapter", checked_by=None, error_code="",
):
    """Persist a bounded health observation supplied by a trusted provider adapter."""
    from django.core.exceptions import PermissionDenied, ValidationError
    from .models import IntegrationHealthEvent

    if not isinstance(outcome, str) or outcome not in {IntegrationHealthEvent.Outcome.SUCCESS, IntegrationHealthEvent.Outcome.FAILURE}:
        raise ValidationError("Unknown health-check outcome.")
    if not isinstance(source, str) or source not in {IntegrationHealthEvent.Source.ADAPTER, IntegrationHealthEvent.Source.MANUAL}:
        raise ValidationError("Unknown health-check source.")
    if source == IntegrationHealthEvent.Source.MANUAL:
        if not (
            checked_by and getattr(checked_by, "is_authenticated", False)
            and getattr(checked_by, "is_active", False)
            and getattr(checked_by, "is_staff", False)
        ):
            raise PermissionDenied("An active ETG staff account is required for a manual health check.")
    elif checked_by is not None:
        raise ValidationError("Automated adapter checks cannot impersonate a staff actor.")

    if not isinstance(error_code, str):
        raise ValidationError("error_code must be plain text.")
    code = error_code.strip().lower()
    if outcome == IntegrationHealthEvent.Outcome.SUCCESS:
        if code:
            raise ValidationError("Successful checks cannot include an error code.")
    elif code not in HEALTH_ERROR_CODES:
        raise ValidationError("Use a recognised, non-sensitive provider error code.")

    connection = IntegrationConnection.objects.select_for_update().get(pk=connection_id)
    now = timezone.now()
    if outcome == IntegrationHealthEvent.Outcome.SUCCESS:
        connection.health_status = "healthy"
        connection.consecutive_health_failures = 0
        connection.last_health_error_code = ""
    else:
        connection.health_status = "degraded"
        connection.consecutive_health_failures = min(connection.consecutive_health_failures + 1, 32767)
        connection.last_health_error_code = code
        if connection.consecutive_health_failures >= 3 and connection.status == IntegrationConnection.Status.CONNECTED:
            connection.status = IntegrationConnection.Status.ERROR
    connection.last_health_check_at = now
    # Preserve an already-verified connected state while updating health metadata;
    # this does not promote any other state to connected.
    if connection.status == IntegrationConnection.Status.CONNECTED:
        connection._verified_by_service = True
    connection.save(update_fields=(
        "health_status", "consecutive_health_failures", "last_health_error_code",
        "last_health_check_at", "status", "updated_at",
    ))
    IntegrationHealthEvent.objects.create(
        connection=connection, outcome=outcome, source=source,
        checked_by=checked_by, error_code=code,
    )
    return connection
