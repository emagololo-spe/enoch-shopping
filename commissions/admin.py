from django.contrib import admin

from .models import Commission


@admin.register(Commission)
class CommissionAdmin(admin.ModelAdmin):
    list_display = (
        "order_reference", "seller", "order_amount", "commission_rate",
        "commission_amount", "seller_earnings", "currency", "status", "created_at",
    )
    list_filter = ("status", "currency", "created_at")
    search_fields = ("order_reference", "seller__username", "seller__email", "buyer__username")
    readonly_fields = (
        "seller", "buyer", "order_reference", "currency", "order_amount",
        "commission_rate", "commission_amount", "seller_earnings", "status",
        "notes", "created_at", "updated_at", "paid_at",
    )
    list_select_related = ("seller", "buyer")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    actions = ("mark_approved",)

    @admin.action(description="Approve selected pending commissions for later settlement")
    def mark_approved(self, request, queryset):
        queryset.filter(status=Commission.Status.PENDING).update(
            status=Commission.Status.APPROVED
        )
