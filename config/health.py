"""Read-only ETG application health and operational readiness views."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from users.access_control import has_division_access
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache


def health(request):
    """Minimal liveness endpoint; deliberately reveals no infrastructure detail."""
    return JsonResponse({"status": "ok", "service": "etg-platform"})


def _database_status():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return {"label": "Database connection", "status": "ok", "detail": "A read-only connection check succeeded."}
    except DatabaseError:
        return {"label": "Database connection", "status": "attention", "detail": "The application could not verify its database connection."}


def _migration_status():
    try:
        from django.db.migrations.executor import MigrationExecutor
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if pending:
            return {"label": "Database migrations", "status": "attention", "detail": f"{len(pending)} migration operation(s) remain unapplied. No migration was run."}
        return {"label": "Database migrations", "status": "ok", "detail": "No unapplied migrations were detected."}
    except Exception:
        return {"label": "Database migrations", "status": "unknown", "detail": "Migration state could not be inspected safely."}


def _configuration_status():
    email_backend = getattr(settings, "EMAIL_BACKEND", "")
    console_email = email_backend.endswith("console.EmailBackend")
    media_enabled = bool(getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False))
    cache_backend = settings.CACHES.get("default", {}).get("BACKEND", "")
    return [
        {"label": "Email delivery", "status": "attention" if not email_backend or console_email else "configured", "detail": "Console-only email is not external delivery." if console_email else ("An email backend is configured; delivery has not been tested." if email_backend else "No email backend is configured.")},
        {"label": "Private media storage", "status": "configured" if media_enabled else "attention", "detail": "Storage is enabled; bucket access and malware scanning still require independent verification." if media_enabled else "Private object storage is disabled; local storage is not production-persistent."},
        {"label": "Cache backend", "status": "configured" if cache_backend else "attention", "detail": "A cache backend is declared; runtime connectivity has not been tested." if cache_backend else "No default cache backend is configured."},
        {"label": "Background workers", "status": "unknown", "detail": "No verified worker heartbeat is registered with this health centre yet."},
        {"label": "External integrations", "status": "unknown", "detail": "Provider connectivity is not probed here; each integration requires its own verified health check."},
    ]


@never_cache
@login_required(login_url="/etg/login/")
def etg_health_centre(request):
    """Staff-only, read-only operational overview. Never runs migrations or writes data."""
    if not (
        request.user.is_superuser
        or has_division_access(request.user, "infrastructure", "supervisor")
        or has_division_access(request.user, "business-os", "owner")
    ):
        raise PermissionDenied
    checks = [_database_status(), _migration_status(), *_configuration_status()]
    return render(request, "storefront/etg_health_centre.html", {
        "checks": checks,
        "attention_count": sum(item["status"] == "attention" for item in checks),
        "unknown_count": sum(item["status"] == "unknown" for item in checks),
        "checked_at": timezone.now(),
    })
