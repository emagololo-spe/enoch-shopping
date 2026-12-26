from .models import Notification


def create_notification(user, title, message, *, notification_type="system", related_id=None, related_type=""):
    """Create a validated in-app notification for a known recipient."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    title = str(title or "").strip()
    message = str(message or "").strip()
    if not title or len(title) > 180:
        raise ValueError("Notification title must contain 1 to 180 characters.")
    if not message or len(message) > 2000:
        raise ValueError("Notification message must contain 1 to 2000 characters.")
    allowed_types = {choice[0] for choice in Notification.NOTIFICATION_TYPES}
    if notification_type not in allowed_types:
        raise ValueError("Unsupported notification type.")
    related_type = str(related_type or "").strip()
    if len(related_type) > 50:
        raise ValueError("Notification related_type cannot exceed 50 characters.")
    return Notification.objects.create(
        user=user,
        title=title,
        message=message,
        kind=notification_type,
        notification_type=notification_type,
        related_id=related_id,
        related_type=related_type,
    )
