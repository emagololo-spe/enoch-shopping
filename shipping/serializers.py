from rest_framework import serializers
from .models import CustomerDeliveryLocation, ShippingZone, Shipment, ShipmentLocation, ShipmentEvent, ReturnRequest, DeliveryProof, ReturnRequestEvent


class CustomerDeliveryLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerDeliveryLocation
        fields = [
            "id", "label", "address", "latitude", "longitude",
            "gps_consent", "gps_consent_at", "gps_consent_version",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "gps_consent_at", "gps_consent_version", "created_at", "updated_at"]

    def validate(self, attrs):
        instance = self.instance
        latitude = attrs.get("latitude", getattr(instance, "latitude", None))
        longitude = attrs.get("longitude", getattr(instance, "longitude", None))
        consent = attrs.get("gps_consent", getattr(instance, "gps_consent", False))
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError({"latitude": "Provide both coordinates or neither."})
        if latitude is not None:
            if not consent:
                raise serializers.ValidationError({"gps_consent": "Consent is required before storing a GPS pin."})
            if not -90 <= float(latitude) <= 90:
                raise serializers.ValidationError({"latitude": "Latitude must be between -90 and 90."})
            if not -180 <= float(longitude) <= 180:
                raise serializers.ValidationError({"longitude": "Longitude must be between -180 and 180."})
        return attrs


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


class ReturnRequestEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, allow_null=True)

    class Meta:
        model = ReturnRequestEvent
        fields = ["id", "from_status", "to_status", "action", "note", "actor_username", "created_at"]
        read_only_fields = fields


class ReturnRequestSerializer(serializers.ModelSerializer):
    events = ReturnRequestEventSerializer(many=True, read_only=True)
    user_username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = ReturnRequest
        fields = [
            "id", "order", "order_item", "user", "user_username", "reason", "status", "staff_note",
            "reviewed_by", "reviewed_at", "collected_by", "collected_at",
            "received_by", "received_at", "created_at", "updated_at", "events",
        ]
        read_only_fields = [
            "id", "user", "status", "staff_note", "reviewed_by", "reviewed_at",
            "collected_by", "collected_at", "received_by", "received_at",
            "created_at", "updated_at",
        ]

    def validate(self, attrs):
        order = attrs.get("order")
        order_item = attrs.get("order_item")
        if order_item is not None and order is not None and order_item.order_id != order.pk:
            raise serializers.ValidationError({"order_item": "The selected item must belong to the selected order."})
        return attrs

    def validate_reason(self, value):
        value = str(value or "").strip()
        if len(value) < 10:
            raise serializers.ValidationError("Please describe the return reason in at least 10 characters.")
        if len(value) > 3000:
            raise serializers.ValidationError("Return reason cannot exceed 3000 characters.")
        return value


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
