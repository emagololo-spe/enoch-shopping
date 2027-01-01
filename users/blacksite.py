"""Fail-closed, owner-only ETG Black Site overview.

This first slice is read-only. It deliberately requires a server-side MFA
session assertion from a trusted MFA integration; no MFA assertion is issued
by this module.
"""
import logging
import os
import time
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import ETGAccessControlEvent

logger = logging.getLogger(__name__)


def _enabled():
    return os.getenv("ETG_BLACKSITE_ENABLED", "false").strip().lower() in {"1", "true", "yes"}


def _owner_user_id():
    try:
        return int(os.getenv("ETG_BLACKSITE_OWNER_USER_ID", "0"))
    except (TypeError, ValueError):
        return 0


def _has_recent_mfa(request):
    """Accept only a recent server-session timestamp; never trust request data."""
    value = request.session.get("etg_mfa_verified_at")
    try:
        verified_at = int(value)
    except (TypeError, ValueError):
        return False
    now = int(time.time())
    return 0 <= now - verified_at <= 600


@never_cache
@login_required(login_url="/etg/login/")
@require_GET
def black_site_dashboard(request):
    """Owner-only defensive posture view; never grants access from staff flags."""
    owner_id = _owner_user_id()
    if not _enabled() or not owner_id:
        raise PermissionDenied("ETG Black Site is not enabled for an explicitly configured owner.")
    if not request.user.is_active or request.user.pk != owner_id or not _has_recent_mfa(request):
        logger.warning(
            "ETG Black Site access denied user_id=%s authenticated=%s",
            getattr(request.user, "pk", None),
            bool(getattr(request.user, "is_authenticated", False)),
        )
        raise PermissionDenied("Owner identity and recent MFA verification are required.")

    now = timezone.now()
    events = ETGAccessControlEvent.objects.select_related("actor", "target").order_by(
        "-occurred_at", "-pk"
    )[:20]
    return render(request, "users/black_site_dashboard.html", {
        "checked_at": now,
        "access_changes_24h": ETGAccessControlEvent.objects.filter(
            occurred_at__gte=now - timedelta(hours=24)
        ).count(),
        "access_changes_30d": ETGAccessControlEvent.objects.filter(
            occurred_at__gte=now - timedelta(days=30)
        ).count(),
        "recent_access_events": events,
        "mfa_age_seconds": int(time.time()) - int(request.session["etg_mfa_verified_at"]),
    })
