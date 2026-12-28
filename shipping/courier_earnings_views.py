from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CourierEarning, DeliveryPartnerApplication, FleetDriver


class CourierEarningsSelfView(APIView):
    """A courier can see only their own earnings and reconciliation status."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        independent = DeliveryPartnerApplication.objects.filter(
            user=request.user, status=DeliveryPartnerApplication.Status.APPROVED
        ).exists()
        fleet = FleetDriver.objects.filter(
            user=request.user, active=True, partner__active=True
        ).exists()
        if not request.user.is_active or not (independent or fleet):
            return Response({"detail": "An active approved courier or fleet-driver account is required."}, status=403)

        earnings = CourierEarning.objects.filter(
            courier_user=request.user
        ).select_related("shipment").order_by("-created_at")
        return Response({
            "count": earnings.count(),
            "results": [{
                "earning_id": item.pk,
                "tracking_number": item.shipment.tracking_number,
                "transport_mode": item.transport_mode,
                "currency": item.currency,
                "amount": item.amount,
                "status": item.status,
                "hold_reason": item.hold_reason,
                "recorded_at": item.created_at,
            } for item in earnings],
            "notice": "These are delivery earning records, not proof that a payout has been sent. Finance approval and confirmed settlement are separate.",
        })
