from django.contrib import admin, messages

from users.access_control import has_division_access

from .models import Category, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "parent", "is_active")
    search_fields = ("name", "slug")

    def has_module_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_add_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "supervisor"))

    def has_change_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "supervisor"))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "supervisor"))


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "seller", "category", "price", "currency", "status", "updated_at")
    list_filter = ("status", "currency", "category")
    search_fields = ("name", "sku", "seller__store_name")
    readonly_fields = ("created_at", "updated_at")

    def has_module_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_add_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "staff"))

    def has_change_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "staff"))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "supervisor"))

    def save_model(self, request, obj, form, change):
        if obj.seller_id and obj.status == Product.Status.ACTIVE:
            seller = obj.seller
            if seller.status != seller.Status.VERIFIED:
                self.message_user(
                    request,
                    "A seller must be verified before their product can be published.",
                    level=messages.ERROR,
                )
                return
            if (
                not seller.commission_agreement_approved
                or not seller.commission_agreement_reference.strip()
            ):
                self.message_user(
                    request,
                    "A seller product cannot be published until the Group Owner approves its recorded commission agreement.",
                    level=messages.ERROR,
                )
                return
        super().save_model(request, obj, form, change)
