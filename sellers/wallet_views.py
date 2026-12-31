from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from commissions.finance import seller_wallet_balances
from commissions.models import CommissionEntry, RefundAdjustment
from .models import SellerProfile, SellerPayout


class SellerWalletStatementView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        try:
            seller = SellerProfile.objects.get(user=request.user)
        except SellerProfile.DoesNotExist:
            return Response({"detail": "Create a seller profile first."}, status=404)

        currency = str(request.query_params.get("currency", "")).strip().upper()
        if currency and len(currency) != 3:
            return Response({"detail": "currency must be a three-letter code."}, status=400)
        entries = CommissionEntry.objects.filter(
            seller=seller, status=CommissionEntry.Status.APPROVED
        ).select_related("order_item").order_by("-created_at")
        adjustments = RefundAdjustment.objects.filter(
            commission_entry__seller=seller,
            commission_entry__status=CommissionEntry.Status.APPROVED,
        ).select_related("commission_entry").order_by("-created_at")
        payouts = SellerPayout.objects.filter(seller=seller).order_by("-created_at")
        if currency:
            entries = entries.filter(currency=currency)
            adjustments = adjustments.filter(currency=currency)
            payouts = payouts.filter(currency=currency)
        try:
            limit = min(max(int(request.query_params.get("limit", 50)), 1), 100)
        except (TypeError, ValueError):
            return Response({"detail": "limit must be a whole number from 1 to 100."}, status=400)

        balances = seller_wallet_balances(seller)
        if currency:
            balances = [row for row in balances if row["currency"] == currency]
        return Response({
            "seller": {"id": seller.pk, "store_name": seller.store_name},
            "balances": balances,
            "commission_entries": [{
                "id": entry.pk, "order_reference": entry.order_reference,
                "currency": entry.currency, "gross_amount": str(entry.gross_amount),
                "commission_amount": str(entry.commission_amount),
                "seller_net_amount": str(entry.seller_net_amount),
                "status": entry.status, "created_at": entry.created_at,
            } for entry in entries[:limit]],
            "refund_adjustments": [{
                "id": item.pk, "refund_reference": item.refund_reference,
                "order_reference": item.commission_entry.order_reference,
                "currency": item.currency,
                "refunded_gross_amount": str(item.refunded_gross_amount),
                "seller_net_reversal_amount": str(item.seller_net_reversal_amount),
                "created_at": item.created_at,
            } for item in adjustments[:limit]],
            "payouts": [{
                "id": payout.pk, "amount": str(payout.amount),
                "currency": payout.currency, "status": payout.status,
                "created_at": payout.created_at, "paid_at": payout.paid_at,
            } for payout in payouts[:limit]],
        })
