"""Operational support response targets; configurable through Django settings."""
from datetime import timedelta
from django.conf import settings
from django.utils import timezone

DEFAULT_RESPONSE_TARGET_HOURS = {"urgent": 4, "high": 12, "normal": 48, "low": 72}

def response_target_hours(priority):
    configured = getattr(settings, "ETG_SUPPORT_SLA_HOURS", {})
    raw_value = configured.get(priority, DEFAULT_RESPONSE_TARGET_HOURS.get(priority, 48))
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        value = DEFAULT_RESPONSE_TARGET_HOURS.get(priority, 48)
    return value if value > 0 else DEFAULT_RESPONSE_TARGET_HOURS.get(priority, 48)

def ticket_response_sla(ticket, now=None, first_response_at=None):
    """Measure the first staff response, not the age of a ticket already answered."""
    now = now or timezone.now()
    hours = response_target_hours(ticket.priority)
    due_at = ticket.created_at + timedelta(hours=hours)
    if first_response_at is None:
        first_response_at = ticket.replies.filter(
            author__is_staff=True
        ).order_by("created_at", "pk").values_list("created_at", flat=True).first()
    active = ticket.status not in ("resolved", "closed")
    overdue = active and first_response_at is None and now > due_at
    return {
        "target_hours": hours,
        "due_at": due_at,
        "overdue": overdue,
        "responded": first_response_at is not None,
        "first_response_at": first_response_at,
        "remaining_seconds": max(0, int((due_at - now).total_seconds()))
        if active and first_response_at is None else 0,
    }


def privacy_review_overdue(request_item, now=None):
    """Operational review-age flag; not a statutory privacy response deadline."""
    from datetime import timedelta
    now = now or timezone.now()
    try:
        days = int(getattr(settings, "ETG_PRIVACY_REVIEW_TARGET_DAYS", 7))
    except (TypeError, ValueError):
        days = 7
    if days < 1:
        days = 7
    active = request_item.status in {"received", "reviewing", "needs_information", "approved"}
    due_at = request_item.received_at + timedelta(days=days)
    return {"target_days": days, "due_at": due_at, "overdue": active and now > due_at}
