"""Role-scoped access for ETG logistics dispatch operations."""
from rest_framework.permissions import BasePermission

from users.access_control import has_division_access


class ETGLogisticsDispatchPermission(BasePermission):
    """Dispatch board is readable by Logistics viewers; assignments need supervisors."""

    message = "You do not have the required ETG Logistics division permission."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or not request.user.is_active or not request.user.is_staff:
            return False
        if getattr(view, "action", None) == "assign_dispatch":
            minimum_role = "supervisor"
        else:
            minimum_role = "viewer"
        return has_division_access(request.user, "logistics", minimum_role)


class ETGLogisticsSupervisorPermission(BasePermission):
    """Only staff with explicit Logistics supervisor access may decide assessments."""
    message = "You need ETG Logistics supervisor permission to review delivery assessments."

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and request.user.is_active and request.user.is_staff
            and has_division_access(request.user, "logistics", "supervisor")
        )

class ETGShoppingSupervisorPermission(BasePermission):
    """Require explicit Shopping supervisor access for return decisions."""

    message = "ETG Shopping supervisor access is required for return decisions."

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and request.user.is_staff
            and has_division_access(request.user, "shopping", "supervisor")
        )


class ETGReturnOperationsPermission(BasePermission):
    """Allow explicitly scoped Shopping or Logistics supervisors to handle return custody."""

    message = "Explicit ETG Shopping or Logistics supervisor access is required."

    def has_permission(self, request, view):
        from users.access_control import GLOBAL_ADMIN_GROUP, division_group_name
        user = request.user
        if not (user and user.is_authenticated and user.is_active and user.is_staff):
            return False
        # Superuser status alone is not an operational assignment. Return custody
        # requires an explicit Shopping/Logistics supervisor or global-admin grant.
        allowed_groups = (
            division_group_name("shopping", "supervisor"),
            division_group_name("logistics", "supervisor"),
            GLOBAL_ADMIN_GROUP,
        )
        return user.groups.filter(name__in=allowed_groups).exists()
