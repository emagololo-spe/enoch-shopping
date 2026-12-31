from rest_framework.permissions import BasePermission, SAFE_METHODS

from users.access_control import has_division_access


class CatalogWritePermission(BasePermission):
    """Public catalogue reads; sellers edit their own items; scoped staff manage listings."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_staff:
            return has_division_access(user, "shopping", "staff")
        try:
            from sellers.models import SellerProfile
            seller = user.seller_profile
        except (AttributeError, SellerProfile.DoesNotExist):
            return False
        return seller.status == SellerProfile.Status.VERIFIED

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        if user.is_staff:
            return has_division_access(user, "shopping", "staff")
        return bool(obj.seller_id and obj.seller.user_id == user.id)


class CategoryWritePermission(BasePermission):
    """Only Shopping supervisors (or ETG owners) can change categories."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return has_division_access(request.user, "shopping", "supervisor")
