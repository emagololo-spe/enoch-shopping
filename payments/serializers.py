from rest_framework import serializers

from .models import Payment


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "order",
            "user",
            "provider",
            "reference",
            "amount",
            "currency",
            "customer_phone",
            "status",
            "metadata",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
