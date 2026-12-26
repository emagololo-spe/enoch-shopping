"""Role-scoped access for ETG logistics dispatch operations."""
from rest_framework.permissions import BasePermission

from users.access_control import has_division_access


class ETGLogisticsDispatchPermission(BasePermission):
    """Dispatch board is readable by Logistics viewers; assignments need supervisors."""

    message = "You do not have the required ETG Logistics division permission."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or not request.user.is_staff:
            return False
        if getattr(view, "action", None) == "assign_dispatch":
            minimum_role = "supervisor"
        else:
            minimum_role = "viewer"
        return has_division_access(request.user, "logistics", minimum_role)
