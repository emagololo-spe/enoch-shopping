from rest_framework import serializers

from .models import SellerPayout, SellerPayoutEvent


class SellerPayoutEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SellerPayoutEvent
        fields = [
            "id", "event_type", "previous_status", "new_status",
            "actor", "note", "created_at",
        ]
        read_only_fields = fields


class SellerPayoutSerializer(serializers.ModelSerializer):
    events = SellerPayoutEventSerializer(many=True, read_only=True)

    class Meta:
        model = SellerPayout
        fields = [
            "id", "amount", "currency", "status", "payout_method",
            "destination_reference", "provider_reference",
            "settlement_evidence_reference", "refund_reconciliation_reference",
            "rejection_reason", "created_at", "reviewed_at", "settled_at", "paid_at",
            "events",
        ]
        read_only_fields = [
            "id", "status", "provider_reference", "settlement_evidence_reference",
            "refund_reconciliation_reference", "rejection_reason", "created_at",
            "reviewed_at", "settled_at", "paid_at", "events",
        ]
