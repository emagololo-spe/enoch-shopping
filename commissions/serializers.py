from rest_framework import serializers

from .models import CommissionEntry


class CommissionEntrySerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="order_item.product_name", read_only=True)
    seller_store = serializers.CharField(source="seller.store_name", read_only=True)

    class Meta:
        model = CommissionEntry
        fields = [
            "id",
            "order_reference",
            "product_name",
            "seller_store",
            "currency",
            "gross_amount",
            "commission_rate",
            "commission_amount",
            "seller_net_amount",
            "eligibility_event",
            "status",
            "created_at",
            "approved_at",
        ]
        read_only_fields = fields
