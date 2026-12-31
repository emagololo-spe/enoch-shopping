from rest_framework import serializers

from .models import Payment


class PaymentSerializer(serializers.ModelSerializer):
    # Provider payloads may contain personal data, tokens or processor internals.
    # Only the card client secret needed by the authenticated buyer is exposed.
    metadata = serializers.SerializerMethodField()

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

    def get_metadata(self, obj):
        metadata = obj.metadata or {}
        if obj.provider == "card":
            client_secret = metadata.get("client_secret")
            return {"client_secret": client_secret} if client_secret else {}
        return {}
