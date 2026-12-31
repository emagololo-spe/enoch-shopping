from rest_framework import permissions, viewsets

from .models import CommissionEntry
from .serializers import CommissionEntrySerializer


class CommissionEntryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CommissionEntrySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            CommissionEntry.objects
            .filter(seller__user=self.request.user)
            .select_related("seller", "order_item")
            .order_by("-created_at")
        )


from rest_framework.views import APIView
from rest_framework.response import Response

from .models import RefundAdjustment
from orders.models import RefundRequest
from .services import record_confirmed_refund
from group_finance.permissions import ETGFinancePermission, ETGFinanceSupervisorPermission


class ConfirmedRefundAdjustmentView(APIView):
    """Finance-only evidence recording; does not call a payment provider."""
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request):
        try:
            entry_id = int(request.data.get("commission_entry_id"))
        except (TypeError, ValueError):
            return Response({"detail": "A valid commission_entry_id is required."}, status=400)
        if not request.data.get("refund_request_id"):
            return Response({"detail": "An approved refund_request_id is required."}, status=400)
        try:
            adjustment, created = record_confirmed_refund(
                commission_entry_id=entry_id,
                refunded_gross_amount=request.data.get("refunded_gross_amount"),
                refund_reference=request.data.get("refund_reference"),
                provider_reference=request.data.get("provider_reference"),
                evidence_reference=request.data.get("evidence_reference"),
                reason=request.data.get("reason"),
                idempotency_key=request.headers.get("Idempotency-Key"),
                processed_by=request.user,
                refund_request_id=request.data.get("refund_request_id"),
            )
        except CommissionEntry.DoesNotExist:
            return Response({"detail": "Commission entry not found."}, status=404)
        except RefundRequest.DoesNotExist:
            return Response({"detail": "Refund request not found."}, status=404)
        except (ValueError, TypeError):
            return Response({"detail": "Invalid commission adjustment request."}, status=400)

        return Response({
            "id": adjustment.pk,
            "commission_entry_id": adjustment.commission_entry_id,
            "refund_reference": adjustment.refund_reference,
            "currency": adjustment.currency,
            "refunded_gross_amount": str(adjustment.refunded_gross_amount),
            "commission_reversal_amount": str(adjustment.commission_reversal_amount),
            "seller_net_reversal_amount": str(adjustment.seller_net_reversal_amount),
            "created": created,
            "created_at": adjustment.created_at,
        }, status=201 if created else 200)


class FinanceRefundReconciliationView(APIView):
    """Staff-only read model for approved and provider-confirmed refunds."""

    permission_classes = [ETGFinancePermission]

    def get(self, request):
        from orders.models import RefundRequest

        records = RefundRequest.objects.filter(
            status__in=[RefundRequest.Status.APPROVED, RefundRequest.Status.REFUNDED]
        ).select_related(
            "customer", "order_item", "order_item__order",
            "order_item__commission_entry", "order_item__commission_entry__seller",
            "confirmed_adjustment",
        ).order_by("-updated_at", "-pk")

        results = []
        for refund in records:
            entry = getattr(refund.order_item, "commission_entry", None)
            adjustment = getattr(refund, "confirmed_adjustment", None)
            results.append({
                "refund_request_id": refund.pk,
                "order_id": refund.order_item.order_id,
                "order_item_id": refund.order_item_id,
                "customer_username": refund.customer.username,
                "product_name": refund.order_item.product_name,
                "currency": refund.order_item.order.currency,
                "requested_amount": str(refund.requested_amount),
                "reason": refund.reason,
                "status": refund.status,
                "review_note": refund.review_note,
                "return_request_id": refund.return_request_id,
                "commission_entry_id": entry.pk if entry else None,
                "seller_name": entry.seller.store_name if entry else None,
                "commission_gross_amount": str(entry.gross_amount) if entry else None,
                "adjustment": ({
                    "id": adjustment.pk,
                    "refund_reference": adjustment.refund_reference,
                    "provider_reference": adjustment.provider_reference,
                    "evidence_reference": adjustment.evidence_reference,
                    "refunded_gross_amount": str(adjustment.refunded_gross_amount),
                    "commission_reversal_amount": str(adjustment.commission_reversal_amount),
                    "seller_net_reversal_amount": str(adjustment.seller_net_reversal_amount),
                    "created_at": adjustment.created_at,
                } if adjustment else None),
                "created_at": refund.created_at,
                "updated_at": refund.updated_at,
            })
        return Response({"count": len(results), "results": results})
