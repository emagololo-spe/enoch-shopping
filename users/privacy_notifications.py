"""Privacy-request notifications: in-app only, with no private request text or staff notes."""
from notifications.models import Notification


def notify_privacy_request_customer(item, *, received=False):
    if received:
        title = "Privacy request received"
        message = f"ETG received your privacy request #{item.pk}. You can track its progress in your Privacy Centre."
    else:
        title = "Privacy request update"
        status_label = item.get_status_display()
        if item.status == item.Status.NEEDS_INFORMATION:
            message = f"ETG needs more information for privacy request #{item.pk}. Open your Privacy Centre or contact ETG Support."
        elif item.status == item.Status.COMPLETED:
            message = f"ETG has marked privacy request #{item.pk} as completed. Open your Privacy Centre for the current status."
        elif item.status == item.Status.REJECTED:
            message = f"ETG has updated privacy request #{item.pk}. Please open your Privacy Centre or contact ETG Support."
        else:
            message = f"Your ETG privacy request #{item.pk} is now: {status_label}. Open your Privacy Centre to track it."
    return Notification.objects.create(
        user=item.requester,
        title=title,
        message=message,
        kind="privacy_request",
        notification_type="account",
        related_id=item.pk,
        related_type="privacy_request",
    )
