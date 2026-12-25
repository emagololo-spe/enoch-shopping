from rest_framework.permissions import BasePermission, SAFE_METHODS


class CatalogWritePermission(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return request.user.is_authenticated and (
            request.user.is_staff or hasattr(request.user, "seller_profile")
        )

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if request.user.is_staff:
            return True
        # Platform-owned products have no seller and can only be changed by staff.
        return bool(
            obj.seller_id
            and obj.seller.user_id == request.user.id
        )


class CategoryWritePermission(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or (
            request.user.is_authenticated and request.user.is_staff
        )
