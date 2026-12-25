from rest_framework import serializers
from .models import ShippingZone, Shipment, ShipmentLocation, ShipmentEvent, ReturnRequest, DeliveryProof


class ShippingZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShippingZone
        fields = "__all__"


class ShipmentLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShipmentLocation
        fields = [
            "id",
            "latitude",
            "longitude",
            "accuracy",
            "address",
            "status",
            "status_note",
            "timestamp",
        ]


class ShipmentEventSerializer(serializers.ModelSerializer):
    event_type_display = serializers.CharField(source="get_event_type_display", read_only=True)

    class Meta:
        model = ShipmentEvent
        fields = [
            "id",
            "event_type",
            "event_type_display",
            "title",
            "description",
            "location",
            "latitude",
            "longitude",
            "timestamp",
        ]


class DeliveryProofSerializer(serializers.ModelSerializer):
    method_display = serializers.CharField(source="get_method_display", read_only=True)

    class Meta:
        model = DeliveryProof
        fields = ["recipient_name", "method", "method_display", "delivery_note", "recorded_at"]
        read_only_fields = fields


class ShipmentSerializer(serializers.ModelSerializer):
    locations = ShipmentLocationSerializer(many=True, read_only=True)
    events = ShipmentEventSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    delivery_proof = DeliveryProofSerializer(read_only=True)

    class Meta:
        model = Shipment
        fields = [
            "id",
            "order",
            "carrier",
            "tracking_number",
            "status",
            "status_display",
            "estimated_delivery",
            "actual_delivery_date",
            "origin_address",
            "origin_latitude",
            "origin_longitude",
            "destination_address",
            "destination_latitude",
            "destination_longitude",
            "current_latitude",
            "current_longitude",
            "last_location_update",
            "locations",
            "events",
            "delivery_proof",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["tracking_number", "created_at", "updated_at"]


class ReturnRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnRequest
        fields = "__all__"
        read_only_fields = ["user", "status", "created_at", "updated_at"]


class SellerItemFulfilmentEventSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import SellerItemFulfilmentEvent
        model = SellerItemFulfilmentEvent
        fields = ["id", "previous_status", "new_status", "note", "created_at"]


class SellerItemFulfilmentSerializer(serializers.ModelSerializer):
    seller_name = serializers.CharField(source="seller.store_name", read_only=True)
    order_id = serializers.IntegerField(source="order_item.order_id", read_only=True)
    product_name = serializers.CharField(source="order_item.product_name", read_only=True)
    quantity = serializers.IntegerField(source="order_item.quantity", read_only=True)
    currency = serializers.CharField(source="order_item.order.currency", read_only=True)
    order_status = serializers.CharField(source="order_item.order.status", read_only=True)
    payment_method = serializers.CharField(source="order_item.order.payment_method", read_only=True)
    events = SellerItemFulfilmentEventSerializer(many=True, read_only=True)

    class Meta:
        from .models import SellerItemFulfilment
        model = SellerItemFulfilment
        fields = [
            "id", "seller_name", "order_id", "product_name", "quantity", "currency",
            "order_status", "payment_method", "status", "events",
            "created_at", "updated_at",
        ]
        read_only_fields = fields
