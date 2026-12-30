"""Read-only cybersecurity oversight for ETG access governance.

This centre reports on access-control administration; it is not an intrusion
detection system, vulnerability scanner, or substitute for provider monitoring.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.contrib.auth.decorators import login_required

from .access_control import GLOBAL_ADMIN_GROUP, has_division_access
from .models import ETGAccessControlEvent, ETGStaffInvitation


@never_cache
@login_required(login_url="/etg/login/")
@require_GET
def security_operations_centre(request):
    """Expose aggregate access-risk indicators; detailed events need supervisor scope."""
    if not has_division_access(request.user, "cybersecurity", "viewer"):
        raise PermissionDenied("Cybersecurity division access is required.")

    now = timezone.now()
    day_ago = now - timedelta(hours=24)
    month_ago = now - timedelta(days=30)
    User = get_user_model()

    active_staff = User.objects.filter(is_active=True, is_staff=True)
    privileged_staff = active_staff.filter(
        Q(is_superuser=True) | Q(groups__name=GLOBAL_ADMIN_GROUP)
    ).distinct()
    owner_groups = Group.objects.filter(
        name__startswith="ETG:DIVISION:", name__endswith=":owner"
    )
    owner_users = active_staff.filter(groups__in=owner_groups).distinct()

    pending_invitations = ETGStaffInvitation.objects.filter(
        accepted_at__isnull=True,
        revoked_at__isnull=True,
        expires_at__gt=now,
    )
    recent_events = ETGAccessControlEvent.objects.filter(occurred_at__gte=month_ago)
    elevated_grants = recent_events.filter(
        Q(action=ETGAccessControlEvent.Action.HR_GRANTED)
        | Q(action=ETGAccessControlEvent.Action.PRODUCT_OWNER_GRANTED)
        | Q(
            action=ETGAccessControlEvent.Action.DIVISION_GRANTED,
            role__in=("supervisor", "owner"),
        )
    )

    can_review_events = has_division_access(request.user, "cybersecurity", "supervisor")
    context = {
        "checked_at": now,
        "can_review_events": can_review_events,
        "metrics": {
            "active_staff": active_staff.count(),
            "privileged_staff": privileged_staff.count(),
            "division_owners": owner_users.count(),
            "pending_invitations": pending_invitations.count(),
            "invitations_expiring_7d": pending_invitations.filter(
                expires_at__lte=now + timedelta(days=7)
            ).count(),
            "access_changes_24h": ETGAccessControlEvent.objects.filter(
                occurred_at__gte=day_ago
            ).count(),
            "access_changes_30d": recent_events.count(),
            "elevated_grants_30d": elevated_grants.count(),
        },
        "recent_access_events": (
            recent_events.select_related("actor", "target")
            .order_by("-occurred_at", "-pk")[:50]
            if can_review_events else ETGAccessControlEvent.objects.none()
        ),
    }
    return render(request, "users/security_operations_centre.html", context)
