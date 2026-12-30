from django.contrib import admin, messages

from users.access_control import has_division_access

from .models import Category, InventoryAdjustmentRequest, InventoryCountSubmission, Product, StockMovement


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
    readonly_fields = ("created_at", "updated_at", "stock_quantity")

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


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "product", "actor", "movement_type", "quantity_delta", "quantity_before",
        "quantity_after", "source_reference", "reason", "created_at",
    )
    list_filter = ("created_at",)
    list_filter = ("movement_type", "created_at")
    search_fields = ("product__name", "product__sku", "actor__username", "reason", "source_reference")
    readonly_fields = (
        "product", "actor", "quantity_delta", "quantity_before",
        "quantity_after", "reason", "idempotency_key", "created_at",
    )
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return bool(request.method in ("GET", "HEAD", "OPTIONS") and (
            request.user.is_superuser
            or has_division_access(request.user, "shopping", "viewer")
        ))

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(
            request.user, "shopping", "viewer"
        ))


@admin.register(InventoryAdjustmentRequest)
class InventoryAdjustmentRequestAdmin(admin.ModelAdmin):
    list_display = (
        "product", "actor", "quantity_delta", "status",
        "reviewed_by", "created_at", "reviewed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("product__name", "actor__username", "reason")
    readonly_fields = (
        "product", "actor", "quantity_delta", "reason", "idempotency_key",
        "status", "reviewed_by", "review_note", "reviewed_at", "created_at",
    )
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return bool(request.method in ("GET", "HEAD", "OPTIONS") and (
            request.user.is_superuser
            or has_division_access(request.user, "shopping", "viewer")
        ))

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(
            request.user, "shopping", "viewer"
        ))


@admin.register(InventoryCountSubmission)
class InventoryCountSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "product", "actor", "system_available_quantity",
        "counted_available_quantity", "variance", "status",
        "reviewed_by", "created_at", "reviewed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("product__name", "product__sku", "actor__username", "reason")
    readonly_fields = (
        "product", "actor", "system_available_quantity",
        "counted_available_quantity", "variance", "reason", "idempotency_key",
        "status", "reviewed_by", "review_note", "reviewed_at", "created_at",
    )
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return bool(request.method in ("GET", "HEAD", "OPTIONS") and (
            request.user.is_superuser
            or has_division_access(request.user, "shopping", "viewer")
        ))

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(
            request.user, "shopping", "viewer"
        ))
