from unicodedata import category

from .models import Notification


def _plain_text(value, field, *, max_length, allow_newlines=False):
    if not isinstance(value, str):
        raise ValueError(f"Notification {field} must be plain text.")
    value = value.strip()
    if not value or len(value) > max_length:
        raise ValueError(f"Notification {field} must contain 1 to {max_length} characters.")
    permitted = {"\\t", "\\n"} if allow_newlines else set()
    if any(category(char) == "Cc" and char not in permitted for char in value):
        raise ValueError(f"Notification {field} contains unsupported control characters.")
    return value


def create_notification(user, title, message, *, notification_type="system", related_id=None, related_type=""):
    """Create a validated in-app notification for a known recipient."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    title = _plain_text(title, "title", max_length=180)
    message = _plain_text(message, "message", max_length=2000, allow_newlines=True)
    allowed_types = {choice[0] for choice in Notification.NOTIFICATION_TYPES}
    if not isinstance(notification_type, str) or notification_type not in allowed_types:
        raise ValueError("Unsupported notification type.")
    if related_id is not None and (
        isinstance(related_id, bool) or not isinstance(related_id, int) or related_id < 1
    ):
        raise ValueError("Notification related_id must be a positive integer.")
    if related_type == "":
        related_type = ""
    else:
        related_type = _plain_text(related_type, "related_type", max_length=50)
    if (related_id is None) != (not related_type):
        raise ValueError("Notification related_id and related_type must be supplied together.")
    return Notification.objects.create(
        user=user,
        title=title,
        message=message,
        kind=notification_type,
        notification_type=notification_type,
        related_id=related_id,
        related_type=related_type,
    )
