from rest_framework.permissions import BasePermission, SAFE_METHODS

from users.access_control import has_division_access


class SellerOwnerOrReadOnly(BasePermission):
    """Seller-owned profile edits; ETG staff need Shopping supervisor access."""
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if obj.user_id == request.user.id:
            return True
        return has_division_access(request.user, "shopping", "supervisor")
