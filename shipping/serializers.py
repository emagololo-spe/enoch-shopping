from rest_framework import serializers
from .models import CustomerDeliveryLocation, ShippingZone, Shipment, ShipmentLocation, ShipmentEvent, ReturnRequest, ReturnStockDisposition, DeliveryProof, ReturnRequestEvent, DeliveryPartnerApplication


class CustomerDeliveryLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerDeliveryLocation
        fields = [
            "id", "label", "address", "latitude", "longitude",
            "gps_consent", "gps_consent_at", "gps_consent_version",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "gps_consent_at", "gps_consent_version", "created_at", "updated_at"]

    @staticmethod
    def _validate_location_text(value, minimum=1):
        if not isinstance(value, str):
            raise serializers.ValidationError("Enter plain text.")
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise serializers.ValidationError("Control characters are not allowed.")
        cleaned = value.strip()
        if len(cleaned) < minimum:
            raise serializers.ValidationError("This field cannot be blank.")
        return cleaned

    def validate_label(self, value):
        return self._validate_location_text(value, minimum=0)

    def validate_address(self, value):
        return self._validate_location_text(value, minimum=5)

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


class CustomerReturnStockDispositionSerializer(serializers.ModelSerializer):
    """Customer-safe inspection outcome; never exposes internal inspection/review notes or staff IDs."""

    decision_display = serializers.CharField(source="get_decision_display", read_only=True)

    class Meta:
        model = ReturnStockDisposition
        fields = ["decision", "decision_display", "quantity", "created_at"]
        read_only_fields = fields


class CustomerReturnRequestEventSerializer(serializers.ModelSerializer):
    """Public timeline metadata; staff-only notes and usernames stay private."""

    class Meta:
        model = ReturnRequestEvent
        fields = ["id", "from_status", "to_status", "action", "created_at"]
        read_only_fields = fields


class ReturnRequestSerializer(serializers.ModelSerializer):
    events = serializers.SerializerMethodField()
    stock_disposition = CustomerReturnStockDispositionSerializer(read_only=True)
    user_username = serializers.CharField(source="user.username", read_only=True)

    def get_events(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated and user.is_staff:
            from users.access_control import has_division_access
            if has_division_access(user, "shopping", "viewer"):
                return ReturnRequestEventSerializer(obj.events.all(), many=True).data
        return CustomerReturnRequestEventSerializer(obj.events.all(), many=True).data

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        staff_view = False
        if user and user.is_authenticated and user.is_staff:
            from users.access_control import has_division_access
            staff_view = has_division_access(user, "shopping", "viewer")
        if not staff_view:
            for name in ("staff_note", "reviewed_by", "collected_by", "received_by"):
                fields.pop(name, None)
        return fields

    class Meta:
        model = ReturnRequest
        fields = [
            "id", "order", "order_item", "user", "user_username", "reason", "status", "staff_note",
            "reviewed_by", "reviewed_at", "collected_by", "collected_at",
            "received_by", "received_at", "created_at", "updated_at", "events", "stock_disposition",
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
        if not isinstance(value, str):
            raise serializers.ValidationError("Return reason must be plain text.")
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise serializers.ValidationError("Return reason cannot contain control characters.")
        value = value.strip()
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


class DeliveryPartnerApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryPartnerApplication
        fields = ["id", "full_name", "phone", "transport_mode", "service_area", "licence_number", "vehicle_registration", "terms_accepted", "status", "submitted_at", "reviewed_at", "review_note"]
        read_only_fields = ["id", "status", "submitted_at", "reviewed_at", "review_note"]

    @staticmethod
    def _clean_text(value, field_name, minimum=0):
        if not isinstance(value, str):
            raise serializers.ValidationError("Enter plain text.")
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise serializers.ValidationError("Control characters are not allowed.")
        value = " ".join(value.split())
        if len(value) < minimum:
            raise serializers.ValidationError("Enter at least %s characters." % minimum)
        return value

    def validate_full_name(self, value):
        value = self._clean_text(value, "full_name", minimum=3)
        return value

    def validate_service_area(self, value):
        return self._clean_text(value, "service_area", minimum=2)

    def validate_phone(self, value):
        if not isinstance(value, str):
            raise serializers.ValidationError("Enter a phone number as plain text.")
        value = value.strip()
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise serializers.ValidationError("Control characters are not allowed.")
        if any(char not in "+0123456789 ()-." for char in value):
            raise serializers.ValidationError("Use only digits and standard phone-number punctuation.")
        digits = "".join(ch for ch in value if ch in "0123456789")
        if len(digits) < 9 or len(digits) > 15:
            raise serializers.ValidationError("Enter a valid phone number with 9 to 15 ASCII digits.")
        return value

    def validate_licence_number(self, value):
        return self._clean_text(value, "licence_number")

    def validate_vehicle_registration(self, value):
        return self._clean_text(value, "vehicle_registration")

    def validate_terms_accepted(self, value):
        if value is not True:
            raise serializers.ValidationError("You must accept the delivery partner terms to apply.")
        return value

    def validate(self, attrs):
        mode = attrs.get("transport_mode")
        if mode in {"motorcycle", "car", "van"} and not attrs.get("licence_number"):
            raise serializers.ValidationError({"licence_number": "A valid driving licence is required for this transport mode."})
        if mode in {"motorcycle", "car", "van"} and not attrs.get("vehicle_registration"):
            raise serializers.ValidationError({"vehicle_registration": "Enter the vehicle registration for this transport mode."})
        return attrs
