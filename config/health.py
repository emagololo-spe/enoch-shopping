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


@never_cache
def health(request):
    """Minimal, non-cacheable liveness endpoint; reveals no infrastructure detail."""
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


def _payment_provider_status():
    """Report payment adapter configuration without exposing secrets or probing providers."""
    from payments.providers import get_payment_provider

    mtn = get_payment_provider("mtn_momo")
    mtn_ready = mtn.configured()
    rows = [{
        "label": "MTN MoMo collection and status",
        "status": "configured" if mtn_ready else "attention",
        "detail": (
            "Adapter credentials and environment settings are present. This read-only check does not verify merchant approval, network connectivity, settlement account ownership or live collection."
            if mtn_ready else
            "MTN MoMo is not ready. Sandbox/production merchant credentials and the approved collection environment must be configured; no live collection is enabled by this check."
        ),
    }, {
        "label": "Airtel Money Uganda",
        "status": "attention",
        "detail": "Disabled until the merchant-specific Uganda collection, callback authentication and transaction-status contract is verified and implemented. Credentials alone do not enable it.",
    }]
    card = get_payment_provider("card")
    rows.append({
        "label": "Card processing",
        "status": "attention",
        "detail": (
            "Stripe API credentials are present. The signed webhook handler is implemented, but the customer-side Stripe.js confirmation flow and end-to-end sandbox checkout remain unverified. Live collection must stay disabled."
            if card.configured() else
            "Stripe API credentials are not configured. The signed webhook handler exists but cannot verify provider events until private credentials are configured; customer-side checkout and sandbox verification also remain outstanding."
        ),
    })
    import os
    stripe_key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    stripe_webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    stripe_environment_valid = stripe_key.startswith(("sk_test_", "sk_live_"))
    stripe_webhook_configured = bool(stripe_environment_valid and stripe_webhook_secret)
    rows.append({
        "label": "Payment webhooks",
        "status": "attention",
        "detail": (
            "Stripe signed-event verification, event-mode checks and payment-reference/amount/currency matching are implemented; the private endpoint secret and API key are configured. End-to-end sandbox delivery is still unverified. MTN and Airtel callbacks remain fail-closed until their provider-specific authentication and replay controls are implemented."
            if stripe_webhook_configured else
            "Stripe signed-webhook verification is implemented, but its private endpoint secret and valid API key are not both configured. MTN and Airtel callbacks remain fail-closed until their provider-specific authentication and replay controls are implemented."
        ),
    })
    return rows


def _worker_health_status(now=None):
    """Summarise worker heartbeat records without exposing instance identifiers."""
    from datetime import timedelta
    from integrations.models import ETGWorkerHeartbeat
    now = now or timezone.now()
    try:
        stale_after = max(30, int(getattr(settings, "ETG_WORKER_HEARTBEAT_STALE_SECONDS", 180)))
    except (TypeError, ValueError):
        stale_after = 180
    cutoff = now - timedelta(seconds=stale_after)
    try:
        total = ETGWorkerHeartbeat.objects.count()
        fresh = ETGWorkerHeartbeat.objects.filter(status=ETGWorkerHeartbeat.Status.RUNNING, last_seen_at__gte=cutoff).count()
        stale = ETGWorkerHeartbeat.objects.filter(status=ETGWorkerHeartbeat.Status.RUNNING, last_seen_at__lt=cutoff).count()
        errors = ETGWorkerHeartbeat.objects.filter(status=ETGWorkerHeartbeat.Status.ERROR).count()
    except DatabaseError:
        return {"label": "Background workers", "status": "unknown", "detail": "Worker heartbeat records are not readable yet; database schema or connectivity needs attention."}
    if not total:
        status, detail = "unknown", "No worker heartbeat has been registered. Background processing is not verified."
    elif stale or errors:
        status = "attention"
        detail = f"{fresh} running worker heartbeat(s) are fresh; {stale} running heartbeat(s) are stale and {errors} worker(s) report errors. Worker identity and host details are withheld."
    else:
        status, detail = "ok", f"{fresh} running worker heartbeat(s) are fresh; stopped workers are not counted as available."
    return {"label": "Background workers", "status": status, "detail": detail}


def _integration_health_status(now=None):
    """Use recent recorded observations; never infer health from a connected badge."""
    from datetime import timedelta
    from integrations.models import IntegrationConnection
    now = now or timezone.now()
    try:
        stale_after = max(60, int(getattr(settings, "ETG_INTEGRATION_HEALTH_STALE_SECONDS", 86400)))
    except (TypeError, ValueError):
        stale_after = 86400
    cutoff = now - timedelta(seconds=stale_after)
    try:
        total = IntegrationConnection.objects.count()
        recent = IntegrationConnection.objects.filter(last_health_check_at__gte=cutoff)
        healthy = recent.filter(health_status="healthy").count()
        degraded = IntegrationConnection.objects.filter(health_status="degraded").count()
        recent_unknown = recent.exclude(health_status__in=("healthy", "degraded")).count()
        unchecked = total - recent.count()
    except DatabaseError:
        return {"label": "External integrations", "status": "unknown", "detail": "Integration health records are not readable yet; database schema or connectivity needs attention."}
    if not total or not recent.exists():
        status, detail = "unknown", "No recent recorded provider health observations exist. Connected status alone is not treated as a live health check."
    elif degraded:
        status = "attention"
        detail = f"{healthy} connection(s) have recent healthy observations; {degraded} are degraded, {recent_unknown} recent result(s) are unknown and {unchecked} have no recent check."
    elif unchecked or recent_unknown:
        status = "unknown"
        detail = f"{healthy} connection(s) have recent healthy observations; {recent_unknown} recent result(s) are unknown and {unchecked} have no recent check. No provider credentials or payloads are exposed."
    elif healthy:
        status, detail = "ok", f"All {healthy} integration connection(s) have a recent healthy observation. This does not replace provider authentication or transaction testing."
    else:
        status, detail = "unknown", "Recent provider observations do not contain a verified healthy or degraded result."
    return {"label": "External integrations", "status": status, "detail": detail}


def _incident_health_status():
    """Expose aggregate incident counts only to the protected operations centre."""
    from integrations.models import ETGOperationalIncident
    try:
        active = ETGOperationalIncident.objects.exclude(status=ETGOperationalIncident.Status.RESOLVED)
        opened = active.filter(status=ETGOperationalIncident.Status.OPEN).count()
        acknowledged = active.filter(status=ETGOperationalIncident.Status.ACKNOWLEDGED).count()
        critical = active.filter(severity=ETGOperationalIncident.Severity.CRITICAL).count()
        has_history = ETGOperationalIncident.objects.exists()
    except DatabaseError:
        return {"label": "Operational incident register", "status": "unknown", "detail": "Incident records are not readable yet; database schema or connectivity needs attention."}
    status = "attention" if critical or opened else ("unknown" if not has_history else "ok")
    detail = f"{opened} open, {acknowledged} acknowledged and {critical} critical active incident(s). Incident descriptions are not shown in this summary."
    return {"label": "Operational incident register", "status": status, "detail": detail}

def _cache_status():
    """Verify that the configured cache can complete a harmless read operation."""
    try:
        from django.core.cache import cache
        cache.get("etg:health:read-probe")
    except Exception:
        return {
            "label": "Cache backend",
            "status": "attention",
            "detail": "The configured cache backend could not complete a read operation. Verify connectivity and credentials; no cache values were changed by this check.",
        }
    backend = settings.CACHES.get("default", {}).get("BACKEND", "")
    if not backend:
        return {
            "label": "Cache backend",
            "status": "attention",
            "detail": "No default cache backend is configured.",
        }
    return {
        "label": "Cache backend",
        "status": "ok",
        "detail": "A read-only cache operation succeeded. Shared cross-worker behaviour, persistence and rate-limit consistency still require separate verification.",
    }


def _configuration_status():
    email_backend = getattr(settings, "EMAIL_BACKEND", "")
    console_email = email_backend.endswith("console.EmailBackend")
    email_host = bool(getattr(settings, "EMAIL_HOST", "").strip())
    email_sender = bool(getattr(settings, "DEFAULT_FROM_EMAIL", "").strip())
    email_ready = bool(email_backend and not console_email and email_host and email_sender)
    media_enabled = bool(getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False))
    media_bucket = bool(getattr(settings, "ETG_MEDIA_STORAGE_BUCKET", ""))
    media_region = bool(getattr(settings, "ETG_MEDIA_STORAGE_REGION", ""))
    media_scanner_enabled = bool(getattr(settings, "ETG_MEDIA_SCAN_ENABLED", False))
    media_scanner_host = bool(getattr(settings, "ETG_MEDIA_SCAN_CLAMAV_HOST", ""))
    trade_storage_enabled = bool(getattr(settings, "ETG_TRADE_STORAGE_ENABLED", False))
    trade_bucket = bool(getattr(settings, "ETG_TRADE_STORAGE_BUCKET", ""))
    trade_scanner_enabled = bool(getattr(settings, "ETG_TRADE_SCAN_ENABLED", False))
    sms_backend = bool(getattr(settings, "ETG_SMS_BACKEND", "").strip())
    live_money_enabled = bool(__import__("os").getenv("ETG_LIVE_MONEY_ENABLED", "false").strip().lower() in {"1", "true", "yes"})
    cache_backend = settings.CACHES.get("default", {}).get("BACKEND", "")
    media_ready = media_enabled and media_bucket and media_region and media_scanner_enabled and media_scanner_host
    trade_ready = trade_storage_enabled and trade_bucket and trade_scanner_enabled and bool(getattr(settings, "ETG_TRADE_SCAN_CLAMAV_HOST", ""))
    return [
        *_payment_provider_status(),
        {
            "label": "Email delivery",
            "status": "configured" if email_ready else "attention",
            "detail": (
                "An external email backend, host and sender are configured; actual delivery, domain verification and bounce handling still need testing."
                if email_ready else
                "External email is not ready: configure a real delivery backend, SMTP/API host and verified sender. Console output or an SMTP backend with no host is not customer email delivery."
            ),
        },
        {
            "label": "SMS verification delivery",
            "status": "configured" if sms_backend else "attention",
            "detail": (
                "An SMS backend is named; provider credentials, sender approval, delivery, throttling and OTP abuse controls still require verification."
                if sms_backend else
                "No SMS delivery backend is configured. Phone OTP cannot be treated as delivered until an approved provider is configured and tested."
            ),
        },
        {
            "label": "Customer media storage and scanning",
            "status": "configured" if media_ready else "attention",
            "detail": (
                "Object-storage settings and a malware-scanner endpoint are configured; bucket permissions, encryption, quarantine and scan enforcement still need end-to-end verification."
                if media_ready else
                "Customer media is not production-ready. A private bucket, region and malware-scanner endpoint must all be configured before enabling uploads."
            ),
        },
        {
            "label": "Private trade evidence storage",
            "status": "configured" if trade_ready else "attention",
            "detail": (
                "Private trade storage and scanner endpoint settings are present; private access, encryption, quarantine and retention still need verification."
                if trade_ready else
                "Private trade-document storage and scanning are not fully configured; keep evidence uploads disabled until both controls are verified."
            ),
        },
        {
            "label": "Live money safety switch",
            "status": "attention" if live_money_enabled else "ok",
            "detail": (
                "The live-money switch is enabled. This health check does not verify merchant approval, payment certification or production authorisation; confirm the formal release approval before processing funds."
                if live_money_enabled else
                "Live money processing is disabled. Keep it disabled until provider onboarding, sandbox certification, reconciliation and explicit production approval are complete."
            ),
        },
        _cache_status(),
        _worker_health_status(),
        _integration_health_status(),
        _incident_health_status(),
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
