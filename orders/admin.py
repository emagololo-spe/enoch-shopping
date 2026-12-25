from django.contrib import admin
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import PermissionDenied

from .models import Order, OrderItem, OrderTaxSnapshot, StockReservation, StockReservationEvent, RefundRequest, RefundRequestEvent


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "payment_method", "currency", "total", "created_at")
    list_filter = ("status", "payment_method", "currency")
    search_fields = ("id", "user__username")
    actions = ("confirm_cod_delivery",)

    @admin.action(description="Confirm delivery for COD shipments out for delivery")
    def confirm_cod_delivery(self, request, queryset):
        from shipping.models import Shipment
        from shipping.services import transition_shipment

        for order in queryset:
            if order.payment_method != "cash_on_delivery":
                continue
            shipment = Shipment.objects.filter(order=order).first()
            if not shipment or shipment.status != Shipment.Status.OUT_FOR_DELIVERY:
                continue
            transition_shipment(
                shipment_id=shipment.pk,
                new_status=Shipment.Status.DELIVERED,
                actor=request.user,
                note="COD delivery confirmed by authorised staff in Django admin.",
                delivery_proof={
                    "recipient_name": order.user.get_full_name().strip() or order.user.username or "Customer",
                    "method": "recipient",
                    "delivery_note": "Recipient details recorded by staff during COD delivery confirmation.",
                },
            )



admin.site.register(OrderItem)


@admin.register(OrderTaxSnapshot)
class OrderTaxSnapshotAdmin(admin.ModelAdmin):
    list_display = ("order", "jurisdiction_country", "currency", "status", "tax_amount", "recorded_at")
    list_filter = ("status", "currency", "jurisdiction_country")
    search_fields = ("order__id", "jurisdiction_country", "rule_code")
    readonly_fields = tuple(field.name for field in OrderTaxSnapshot._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



@admin.register(StockReservation)
class StockReservationAdmin(admin.ModelAdmin):
    list_display = ("id", "order_item", "quantity", "state", "expires_at", "consumed_at", "released_at")
    list_filter = ("state",)
    search_fields = ("order_item__order__id", "order_item__product_name")
    readonly_fields = tuple(field.name for field in StockReservation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StockReservationEvent)
class StockReservationEventAdmin(admin.ModelAdmin):
    list_display = ("id", "reservation", "event_type", "reason", "created_at")
    list_filter = ("event_type",)
    search_fields = ("reservation__order_item__order__id", "reason")
    readonly_fields = tuple(field.name for field in StockReservationEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RefundRequest)
class RefundRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "order_item", "customer", "requested_amount", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("order_item__order__id", "customer__username", "reason")
    readonly_fields = tuple(field.name for field in RefundRequest._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RefundRequestEvent)
class RefundRequestEventAdmin(admin.ModelAdmin):
    list_display = ("refund_request", "action", "from_status", "to_status", "actor", "created_at")
    list_filter = ("action", "to_status", "created_at")
    search_fields = ("refund_request__order_item__order__id", "actor__username", "note")
    readonly_fields = tuple(field.name for field in RefundRequestEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
