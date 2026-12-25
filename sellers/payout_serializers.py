from rest_framework import serializers

from .models import SellerPayout


class SellerPayoutSerializer(serializers.ModelSerializer):
    class Meta:
        model = SellerPayout
        fields = [
            "id", "amount", "currency", "status", "payout_method",
            "destination_reference", "provider_reference",
            "settlement_evidence_reference", "refund_reconciliation_reference",
            "rejection_reason", "created_at", "reviewed_at", "settled_at", "paid_at",
        ]
        read_only_fields = [
            "id", "status", "provider_reference", "settlement_evidence_reference",
            "refund_reconciliation_reference", "rejection_reason", "created_at",
            "reviewed_at", "settled_at", "paid_at",
        ]
