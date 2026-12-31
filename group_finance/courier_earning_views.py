from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from shipping.models import CourierEarning, CourierPayoutDestination
from .permissions import ETGFinanceSupervisorPermission
from .services import resolve_courier_earning_hold, review_courier_earning, settle_courier_earning_with_evidence


def _earning_data(earning):
    destination = getattr(earning.courier_user, "courier_payout_destination", None)
    return {
        "id": earning.pk,
        "courier_user_id": earning.courier_user_id,
        "courier_username": earning.courier_user.username,
        "shipment_id": earning.shipment_id,
        "tracking_number": earning.shipment.tracking_number,
        "shipment_status": earning.shipment.status,
        "source_type": earning.source_type,
        "transport_mode": earning.transport_mode,
        "rate_id": earning.rate_id,
        "currency": earning.currency,
        "amount": str(earning.amount) if earning.amount is not None else None,
        "status": earning.status,
        "hold_reason": earning.hold_reason,
        "created_at": earning.created_at,
        "payout_destination": ({
            "method": destination.method,
            "provider_name": destination.provider_name,
            "masked_destination": destination.masked_destination,
            "status": destination.status,
        } if destination else None),
    }


class CourierEarningFinanceQueueView(APIView):
    """Finance-supervisor-only courier earning queue; never exposes recipient tokens."""
    permission_classes = [ETGFinanceSupervisorPermission]

    def get(self, request):
        allowed = {
            CourierEarning.Status.ON_HOLD,
            CourierEarning.Status.PENDING_REVIEW,
            CourierEarning.Status.APPROVED,
            CourierEarning.Status.PAID,
            CourierEarning.Status.CANCELLED,
        }
        requested = request.query_params.get("status")
        if requested and requested not in allowed:
            return Response({"detail": "Unknown courier earning status."}, status=400)
        queryset = CourierEarning.objects.select_related(
            "courier_user", "courier_user__courier_payout_destination", "shipment"
        ).order_by("-created_at", "-pk")
        if requested:
            queryset = queryset.filter(status=requested)
        else:
            queryset = queryset.exclude(status__in=[
                CourierEarning.Status.PAID, CourierEarning.Status.CANCELLED,
            ])
        return Response({"results": [_earning_data(item) for item in queryset[:200]]})


class CourierEarningReviewView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk):
        try:
            earning = review_courier_earning(
                pk, request.user, request.data.get("decision", ""),
                request.data.get("note", ""),
            )
        except CourierEarning.DoesNotExist:
            return Response({"detail": "Courier earning not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_earning_data(earning))


class CourierEarningSettleView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk):
        try:
            earning = settle_courier_earning_with_evidence(
                pk, request.user,
                request.data.get("provider_reference", ""),
                request.data.get("evidence_reference", ""),
                request.data.get("reconciliation_reference", ""),
            )
        except CourierEarning.DoesNotExist:
            return Response({"detail": "Courier earning not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_earning_data(earning))


class CourierEarningHoldResolveView(APIView):
    permission_classes = [ETGFinanceSupervisorPermission]

    def post(self, request, pk):
        try:
            earning = resolve_courier_earning_hold(
                pk, request.user, request.data.get("note", "")
            )
        except CourierEarning.DoesNotExist:
            return Response({"detail": "Courier earning not found."}, status=404)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(_earning_data(earning))
