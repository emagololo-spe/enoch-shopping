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


from .models import CommissionEntry


@admin.register(CommissionEntry)
class CommissionEntryAdmin(admin.ModelAdmin):
    list_display = (
        "order_reference", "seller", "gross_amount", "commission_rate",
        "commission_amount", "seller_net_amount", "currency",
        "eligibility_event", "status", "created_at",
    )
    list_filter = ("status", "eligibility_event", "currency", "created_at")
    search_fields = ("order_reference", "seller__store_name", "buyer__username")
    readonly_fields = (
        "order_item", "seller", "buyer", "order_reference", "currency",
        "gross_amount", "commission_rate", "commission_amount",
        "seller_net_amount", "eligibility_event", "idempotency_key",
        "approved_at", "approved_by", "created_at",
    )
    actions = ("approve_for_payout_review",)

    @admin.action(description="Approve eligible commission entries for payout review")
    def approve_for_payout_review(self, request, queryset):
        from django.utils import timezone
        queryset.filter(status=CommissionEntry.Status.PENDING).update(
            status=CommissionEntry.Status.APPROVED,
            approved_at=timezone.now(),
            approved_by=request.user,
        )


from .models import RefundAdjustment


@admin.register(RefundAdjustment)
class RefundAdjustmentAdmin(admin.ModelAdmin):
    list_display = (
        "refund_reference", "commission_entry", "refunded_gross_amount",
        "commission_reversal_amount", "seller_net_reversal_amount",
        "currency", "processed_by", "created_at",
    )
    search_fields = (
        "refund_reference", "provider_reference", "evidence_reference",
        "commission_entry__order_reference", "commission_entry__seller__store_name",
    )
    list_filter = ("currency", "created_at")
    readonly_fields = (
        "commission_entry", "refund_reference", "provider_reference",
        "evidence_reference", "reason", "currency", "refunded_gross_amount",
        "commission_reversal_amount", "seller_net_reversal_amount",
        "idempotency_key", "processed_by", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
