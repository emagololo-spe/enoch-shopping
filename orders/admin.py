from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from .models import Order, OrderItem


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "payment_method", "currency", "total", "created_at")
    list_filter = ("status", "payment_method", "currency")
    search_fields = ("id", "user__username")
    actions = ("confirm_cod_delivery",)

    @admin.action(description="Confirm delivery for COD orders and record eligible commissions")
    @transaction.atomic
    @transaction.atomic
    def confirm_cod_delivery(self, request, queryset):
        from commissions.services import record_order_commissions
        from commissions.models import CommissionEntry

        for order in queryset.select_for_update():
            if order.payment_method != "cash_on_delivery":
                continue
            if order.status not in {Order.Status.PENDING, Order.Status.PROCESSING, Order.Status.SHIPPED}:
                continue
            order.status = Order.Status.DELIVERED
            order.save(update_fields=["status", "updated_at"])
            record_order_commissions(
                order=order,
                eligibility_event=CommissionEntry.EligibilityEvent.COD_DELIVERED,
            )


admin.site.register(OrderItem)
