from rest_framework import serializers
from .models import Order, OrderItem, RefundRequest, RefundRequestEvent, RefundDispute, RefundDisputeEvent, OrderTaxSnapshot


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = "__all__"


class OrderTaxSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderTaxSnapshot
        fields = "__all__"
        read_only_fields = tuple(field.name for field in OrderTaxSnapshot._meta.fields)



class OrderDeliveryLegSerializer(serializers.ModelSerializer):
    seller_name = serializers.CharField(source="seller.store_name", read_only=True)
    delivery_method = serializers.SerializerMethodField()

    class Meta:
        from shipping.models import OrderDeliveryLeg
        model = OrderDeliveryLeg
        fields = ["id", "seller_name", "delivery_method", "currency", "distance_km", "fee", "created_at"]
        read_only_fields = fields

    def get_delivery_method(self, obj):
        if obj.manual_assessment_id:
            return "manual_address_assessment"
        if obj.quote_id:
            return "gps_road_route"
        return "unknown"


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    tax_snapshot = OrderTaxSnapshotSerializer(read_only=True)
    delivery_legs = OrderDeliveryLegSerializer(many=True, read_only=True)
    shipment_summary = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = "__all__"
        read_only_fields = [
            "user", "subtotal", "shipping_fee", "tax", "total",
            "status", "created_at", "updated_at"
        ]

    def get_shipment_summary(self, obj):
        """Expose customer-safe shipment progress without addresses or GPS."""
        try:
            shipment = obj.shipment
        except AttributeError:
            return None
        # Customer-safe event history: expose only event type and time.
        # Descriptions, free-text locations and GPS coordinates remain private.
        recent_events = list(shipment.events.all()[:10])
        latest_event = recent_events[0] if recent_events else None
        return {
            "tracking_number": shipment.tracking_number,
            "status": shipment.status,
            "status_display": shipment.get_status_display(),
            "estimated_delivery": shipment.estimated_delivery,
            "actual_delivery_date": shipment.actual_delivery_date,
            "last_event_title": latest_event.title if latest_event else "",
            "last_event_at": latest_event.timestamp if latest_event else None,
            "events": [
                {
                    "event_type": event.event_type,
                    "status_display": event.get_event_type_display(),
                    "timestamp": event.timestamp,
                }
                for event in reversed(recent_events)
            ],
            "delivery_confirmed": shipment.status == "delivered" and hasattr(shipment, "delivery_proof"),
        }


class RefundRequestEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, allow_null=True)

    class Meta:
        model = RefundRequestEvent
        fields = ["id", "from_status", "to_status", "action", "actor_username", "note", "created_at"]
        read_only_fields = fields


class RefundDisputeEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, allow_null=True)

    class Meta:
        model = RefundDisputeEvent
        fields = ["id", "from_status", "to_status", "action", "actor_username", "note", "created_at"]
        read_only_fields = fields


class RefundDisputeSerializer(serializers.ModelSerializer):
    events = RefundDisputeEventSerializer(many=True, read_only=True)
    resolved_by_username = serializers.CharField(source="resolved_by.username", read_only=True, allow_null=True)
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = RefundDispute
        fields = ["id", "reason", "status", "resolution_note", "resolved_by_username", "resolved_at", "response_due_at", "is_overdue", "created_at", "events"]
        read_only_fields = fields

    def get_is_overdue(self, obj):
        from django.utils import timezone
        return obj.status == RefundDispute.Status.SUBMITTED and bool(
            obj.response_due_at and obj.response_due_at < timezone.now()
        )


class RefundRequestSerializer(serializers.ModelSerializer):
    events = RefundRequestEventSerializer(many=True, read_only=True)
    dispute = RefundDisputeSerializer(read_only=True)
    customer_username = serializers.CharField(source="customer.username", read_only=True)
    order_id = serializers.IntegerField(source="order_item.order_id", read_only=True)
    product_name = serializers.CharField(source="order_item.product_name", read_only=True)
    currency = serializers.CharField(source="order_item.order.currency", read_only=True)

    class Meta:
        model = RefundRequest
        fields = [
            "id", "order_item", "return_request", "order_id", "customer_username", "product_name", "currency",
            "requested_amount", "reason", "status", "review_note",
            "reviewed_by", "reviewed_at", "created_at", "updated_at", "events", "dispute",
        ]
        read_only_fields = [
            "id", "order_id", "product_name", "currency", "status",
            "review_note", "reviewed_by", "reviewed_at", "created_at", "updated_at",
        ]

    def validate_reason(self, value):
        value = value.strip()
        if len(value) < 5:
            raise serializers.ValidationError("Please explain the refund reason in at least five characters.")
        if len(value) > 1000:
            raise serializers.ValidationError("Refund reason cannot exceed 1,000 characters.")
        return value

    def validate_requested_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Refund amount must be greater than zero.")
        return value
