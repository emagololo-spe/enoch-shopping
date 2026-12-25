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
from .services import record_confirmed_refund


class ConfirmedRefundAdjustmentView(APIView):
    """Finance-only evidence recording; does not call a payment provider."""
    permission_classes = [permissions.IsAdminUser]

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
        except Exception as exc:
            from orders.models import RefundRequest
            if isinstance(exc, RefundRequest.DoesNotExist):
                return Response({"detail": "Refund request not found."}, status=404)
            if not isinstance(exc, ValueError):
                raise
            return Response({"detail": str(exc)}, status=400)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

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
