from django.contrib import admin
from .models import DeliveryPartnerApplication, OrderDeliveryLeg, DeliveryQuote, DeliveryTariff, ManualDeliveryAssessment, ManualDeliveryAssessmentEvent, ShippingZone, Shipment, ShipmentLocation, ShipmentEvent, ReturnRequest, ReturnStockDisposition, SellerItemFulfilment, SellerItemFulfilmentEvent, DeliveryProof, ReturnRequestEvent, ShipmentVerificationChallenge, ShipmentVerificationEvent, DeliveryPartner, FleetDriver, FleetVehicle, ShipmentAssignment, ShipmentAssignmentEvent, CourierEarningRate, CourierEarning, CourierEarningEvent, DeliveryCostAllocation, DeliveryCostAllocationEvent


@admin.register(ShippingZone)
class ShippingZoneAdmin(admin.ModelAdmin):
    list_display = ["name", "active"]
    search_fields = ["name"]


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ["tracking_number", "order", "carrier", "status", "estimated_delivery", "last_location_update"]
    list_filter = ["status", "carrier", "created_at"]
    search_fields = ["tracking_number", "order__id"]
    readonly_fields = ["created_at", "updated_at", "last_location_update", "tracking_number", "status", "actual_delivery_date"]


@admin.register(ShipmentLocation)
class ShipmentLocationAdmin(admin.ModelAdmin):
    list_display = ["shipment", "address", "latitude", "longitude", "status", "timestamp"]
    list_filter = ["status", "timestamp"]
    search_fields = ["shipment__tracking_number", "address"]
    readonly_fields = ["timestamp"]


@admin.register(ShipmentEvent)
class ShipmentEventAdmin(admin.ModelAdmin):
    list_display = ["shipment", "event_type", "title", "location", "actor", "timestamp"]
    list_filter = ["event_type", "timestamp"]
    search_fields = ["shipment__tracking_number", "title", "location", "actor__username"]
    readonly_fields = tuple(field.name for field in ShipmentEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):
    list_display = ["order", "user", "status", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["order__id", "user__username"]
    readonly_fields = tuple(field.name for field in ReturnRequest._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReturnStockDisposition)
class ReturnStockDispositionAdmin(admin.ModelAdmin):
    list_display = ["return_request", "decision", "quantity", "inspected_by", "reviewed_by", "created_at"]
    list_filter = ["decision", "created_at"]
    search_fields = ["return_request__order__id", "review_note", "condition_notes"]
    readonly_fields = tuple(field.name for field in ReturnStockDisposition._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerItemFulfilment)
class SellerItemFulfilmentAdmin(admin.ModelAdmin):
    list_display = ["id", "seller", "order_item", "status", "created_at", "updated_at"]
    list_filter = ["status", "seller"]
    search_fields = ["seller__store_name", "order_item__order__id", "order_item__product_name"]
    readonly_fields = tuple(field.name for field in SellerItemFulfilment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerItemFulfilmentEvent)
class SellerItemFulfilmentEventAdmin(admin.ModelAdmin):
    list_display = ["fulfilment", "previous_status", "new_status", "actor", "created_at"]
    list_filter = ["new_status", "created_at"]
    search_fields = ["fulfilment__seller__store_name", "fulfilment__order_item__order__id", "actor__username"]
    readonly_fields = tuple(field.name for field in SellerItemFulfilmentEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryProof)
class DeliveryProofAdmin(admin.ModelAdmin):
    list_display = ["shipment", "recipient_name", "method", "recorded_by", "recorded_at"]
    list_filter = ["method", "recorded_at"]
    search_fields = ["shipment__tracking_number", "recipient_name", "recorded_by__username"]
    readonly_fields = tuple(field.name for field in DeliveryProof._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReturnRequestEvent)
class ReturnRequestEventAdmin(admin.ModelAdmin):
    list_display = ["return_request", "action", "from_status", "to_status", "actor", "created_at"]
    list_filter = ["action", "to_status", "created_at"]
    search_fields = ["return_request__order__id", "actor__username", "note"]
    readonly_fields = tuple(field.name for field in ReturnRequestEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ShipmentVerificationChallenge)
class ShipmentVerificationChallengeAdmin(admin.ModelAdmin):
    list_display = ["shipment", "purpose", "issued_by", "expires_at", "consumed_at", "attempts"]
    list_filter = ["purpose", "created_at"]
    readonly_fields = tuple(field.name for field in ShipmentVerificationChallenge._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ShipmentVerificationEvent)
class ShipmentVerificationEventAdmin(admin.ModelAdmin):
    list_display = ["challenge", "purpose", "result", "actor", "created_at"]
    list_filter = ["purpose", "result", "created_at"]
    readonly_fields = tuple(field.name for field in ShipmentVerificationEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryPartner)
class DeliveryPartnerAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "phone", "active", "created_at"]
    list_filter = ["active"]
    search_fields = ["name", "code", "phone", "email"]


@admin.register(FleetDriver)
class FleetDriverAdmin(admin.ModelAdmin):
    list_display = ["full_name", "partner", "user", "phone", "licence_number", "active"]
    list_filter = ["partner", "active"]
    search_fields = ["full_name", "phone", "licence_number"]


@admin.register(FleetVehicle)
class FleetVehicleAdmin(admin.ModelAdmin):
    list_display = ["registration_number", "partner", "vehicle_type", "capacity_kg", "active"]
    list_filter = ["partner", "vehicle_type", "active"]
    search_fields = ["registration_number", "vehicle_type"]


@admin.register(ShipmentAssignment)
class ShipmentAssignmentAdmin(admin.ModelAdmin):
    list_display = ["shipment", "partner", "driver", "vehicle", "active", "assigned_at", "released_at"]
    list_filter = ["active", "partner", "assigned_at"]
    search_fields = ["shipment__tracking_number", "driver__full_name", "vehicle__registration_number"]
    readonly_fields = tuple(field.name for field in ShipmentAssignment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ShipmentAssignmentEvent)
class ShipmentAssignmentEventAdmin(admin.ModelAdmin):
    list_display = ["assignment", "action", "actor", "created_at"]
    list_filter = ["action", "created_at"]
    readonly_fields = tuple(field.name for field in ShipmentAssignmentEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(DeliveryTariff)
class DeliveryTariffAdmin(admin.ModelAdmin):
    list_display = ["name", "zone", "currency", "base_fee", "rate_per_km", "minimum_fee", "max_service_distance_km", "effective_from", "effective_until", "active"]
    list_filter = ["active", "currency", "zone"]
    search_fields = ["name", "zone__name"]
    readonly_fields = ["created_at", "updated_at"]

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

@admin.register(DeliveryQuote)
class DeliveryQuoteAdmin(admin.ModelAdmin):
    list_display = ["reference", "customer", "seller", "distance_km", "currency", "fee", "expires_at", "created_at"]
    list_filter = ["currency", "routing_provider", "created_at"]
    search_fields = ["reference", "customer__username", "seller__store_name"]
    readonly_fields = tuple(field.name for field in DeliveryQuote._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(OrderDeliveryLeg)
class OrderDeliveryLegAdmin(admin.ModelAdmin):
    list_display = ["order", "seller", "currency", "distance_km", "fee", "created_at"]
    list_filter = ["currency", "created_at"]
    search_fields = ["order__id", "seller__store_name", "quote__reference"]
    readonly_fields = tuple(field.name for field in OrderDeliveryLeg._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False



@admin.register(DeliveryPartnerApplication)
class DeliveryPartnerApplicationAdmin(admin.ModelAdmin):
    list_display = ["full_name", "phone", "transport_mode", "service_area", "status", "submitted_at"]
    list_filter = ["status", "transport_mode", "submitted_at"]
    search_fields = ["full_name", "phone", "service_area", "user__username"]
    readonly_fields = ["user", "full_name", "phone", "transport_mode", "service_area", "licence_number", "vehicle_registration", "terms_accepted", "submitted_at", "reviewed_by", "reviewed_at", "review_note"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ManualDeliveryAssessment)
class ManualDeliveryAssessmentAdmin(admin.ModelAdmin):
    list_display = ["id", "customer", "seller", "status", "currency_snapshot", "fee_snapshot", "created_at", "expires_at"]
    list_filter = ["status", "currency_snapshot", "created_at"]
    search_fields = ["customer__username", "seller__store_name", "address_snapshot"]
    readonly_fields = tuple(field.name for field in ManualDeliveryAssessment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ManualDeliveryAssessmentEvent)
class ManualDeliveryAssessmentEventAdmin(admin.ModelAdmin):
    list_display = ["assessment", "action", "actor", "created_at"]
    list_filter = ["action", "created_at"]
    search_fields = ["assessment__customer__username", "assessment__seller__store_name", "actor__username"]
    readonly_fields = tuple(field.name for field in ManualDeliveryAssessmentEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CourierEarningRate)
class CourierEarningRateAdmin(admin.ModelAdmin):
    list_display = ["transport_mode", "currency", "amount_per_delivery", "effective_from", "effective_until", "is_active", "approved_by", "approved_at"]
    list_filter = ["transport_mode", "currency", "is_active"]
    search_fields = ["transport_mode", "currency"]
    readonly_fields = ["created_at"]

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CourierEarning)
class CourierEarningAdmin(admin.ModelAdmin):
    list_display = ["shipment", "courier_user", "source_type", "transport_mode", "currency", "amount", "status", "created_at"]
    list_filter = ["status", "source_type", "transport_mode", "currency"]
    search_fields = ["shipment__tracking_number", "courier_user__username", "payment_reference"]
    readonly_fields = tuple(field.name for field in CourierEarning._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CourierEarningEvent)
class CourierEarningEventAdmin(admin.ModelAdmin):
    list_display = ["earning", "action", "actor", "created_at"]
    list_filter = ["action", "created_at"]
    search_fields = ["earning__shipment__tracking_number", "earning__courier_user__username"]
    readonly_fields = tuple(field.name for field in CourierEarningEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryCostAllocation)
class DeliveryCostAllocationAdmin(admin.ModelAdmin):
    list_display = ["delivery_leg", "courier_earning", "currency", "amount", "status", "created_by", "reviewed_by", "created_at"]
    list_filter = ["status", "currency", "created_at"]
    search_fields = ["delivery_leg__order__id", "courier_earning__shipment__tracking_number"]
    readonly_fields = tuple(field.name for field in DeliveryCostAllocation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryCostAllocationEvent)
class DeliveryCostAllocationEventAdmin(admin.ModelAdmin):
    list_display = ["allocation", "action", "actor", "created_at"]
    list_filter = ["action", "created_at"]
    readonly_fields = tuple(field.name for field in DeliveryCostAllocationEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
