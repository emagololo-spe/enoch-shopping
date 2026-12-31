"""Safe, account-scoped in-app notifications for support ticket activity."""
from notifications.models import Notification


def notify_ticket_customer(ticket, *, event):
    if event == "created":
        title = "Support request received"
        message = f"ETG received support request {ticket.reference}. You can follow the conversation in your Customer Communication Centre."
    elif event == "staff_reply":
        title = "New reply from ETG Support"
        message = f"ETG Support replied to {ticket.reference}. Sign in to read the response."
    elif event == "status":
        title = "Support request status updated"
        message = f"Your support request {ticket.reference} is now: {ticket.get_status_display()}. Open your support workspace to view it."
    else:
        raise ValueError("Unsupported support notification event.")
    return Notification.objects.create(
        user=ticket.requester, title=title, message=message,
        kind="support_ticket", notification_type="account",
        related_id=ticket.pk, related_type="support_ticket",
    )


def notify_ticket_assignee(ticket):
    if not ticket.assigned_to:
        return None
    return Notification.objects.create(
        user=ticket.assigned_to,
        title="Customer replied to a support request",
        message=f"A customer added a reply to {ticket.reference}. Sign in to review the conversation.",
        kind="support_ticket", notification_type="account",
        related_id=ticket.pk, related_type="support_ticket",
    )
