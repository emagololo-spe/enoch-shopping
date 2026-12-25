from rest_framework import serializers
from .models import Order, OrderItem, RefundRequest, OrderTaxSnapshot


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = "__all__"


class OrderTaxSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderTaxSnapshot
        fields = "__all__"
        read_only_fields = tuple(field.name for field in OrderTaxSnapshot._meta.fields)


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    tax_snapshot = OrderTaxSnapshotSerializer(read_only=True)

    class Meta:
        model = Order
        fields = "__all__"
        read_only_fields = [
            "user", "subtotal", "shipping_fee", "tax", "total",
            "status", "created_at", "updated_at"
        ]


class RefundRequestSerializer(serializers.ModelSerializer):
    order_id = serializers.IntegerField(source="order_item.order_id", read_only=True)
    product_name = serializers.CharField(source="order_item.product_name", read_only=True)
    currency = serializers.CharField(source="order_item.order.currency", read_only=True)

    class Meta:
        model = RefundRequest
        fields = [
            "id", "order_item", "order_id", "product_name", "currency",
            "requested_amount", "reason", "status", "review_note",
            "reviewed_by", "reviewed_at", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "order_id", "product_name", "currency", "status",
            "review_note", "reviewed_by", "reviewed_at", "created_at", "updated_at",
        ]

    def validate_reason(self, value):
        value = value.strip()
        if len(value) < 5:
            raise serializers.ValidationError("Please explain the refund reason in at least five characters.")
        return value

    def validate_requested_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Refund amount must be greater than zero.")
        return value
