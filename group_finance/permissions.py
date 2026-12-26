"""Division-scoped permissions for ETG finance operations."""
from rest_framework.permissions import BasePermission

from users.access_control import has_division_access


class ETGFinancePermission(BasePermission):
    """Require explicit Finance division access; sensitive actions need supervisor."""

    message = "You do not have the required ETG Finance division permission."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or not request.user.is_staff:
            return False
        if getattr(view, "etg_sensitive_action", False):
            minimum_role = "supervisor"
        elif request.method in ("GET", "HEAD", "OPTIONS"):
            minimum_role = "viewer"
        else:
            minimum_role = "staff"
        return has_division_access(request.user, "finance", minimum_role)


class ETGFinanceSupervisorPermission(BasePermission):
    """Restrict sensitive Finance approvals and settlements to supervisors."""

    message = "Finance supervisor access is required for this operation."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_staff
            and has_division_access(request.user, "finance", "supervisor")
        )
