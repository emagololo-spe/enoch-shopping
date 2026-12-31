from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SellerProfile, SellerPayoutDestination


def _destination_data(destination):
    return {
        "method": destination.method,
        "provider_name": destination.provider_name,
        "masked_destination": destination.masked_destination,
        "status": destination.status,
        "verified_at": destination.verified_at,
    }


class SellerPayoutDestinationView(APIView):
    """Seller-owned private payout destination; Finance alone verifies it."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        seller = SellerProfile.objects.filter(user=request.user).first()
        if seller is None:
            return Response({"detail": "Create a seller profile first."}, status=404)
        destination = SellerPayoutDestination.objects.filter(seller=seller).first()
        if destination is None:
            return Response({"detail": "No payout destination has been registered."}, status=404)
        return Response(_destination_data(destination))

    def put(self, request):
        seller = SellerProfile.objects.filter(user=request.user).first()
        if seller is None:
            return Response({"detail": "Create a seller profile first."}, status=404)
        if seller.status != SellerProfile.Status.VERIFIED:
            return Response({"detail": "Only verified sellers can register a payout destination."}, status=403)
        if any(key in request.data for key in (
            "provider_recipient_reference", "status", "verified_by", "verified_at",
            "verification_evidence_reference",
        )):
            return Response({"detail": "Finance verification fields cannot be supplied by a seller."}, status=400)
        raw_method = request.data.get("method", "")
        raw_provider = request.data.get("provider_name", "")
        raw_masked = request.data.get("masked_destination", "")
        if not all(isinstance(value, str) for value in (raw_method, raw_provider, raw_masked)):
            return Response({"detail": "Method, provider name and masked destination must be plain text."}, status=400)
        if any(ord(char) < 32 or ord(char) == 127 for value in (raw_method, raw_provider, raw_masked) for char in value):
            return Response({"detail": "Payout destination fields cannot contain control characters."}, status=400)
        method = raw_method.strip().lower()
        provider = raw_provider.strip()
        masked = raw_masked.strip()
        if method not in SellerPayoutDestination.Method.values:
            return Response({"detail": "Choose mobile_money or bank."}, status=400)
        if not provider or len(provider) > 80 or not masked or len(masked) > 80:
            return Response({"detail": "Provider name and masked destination are required."}, status=400)
        digits = sum(ch.isdigit() for ch in masked)
        if digits > 8 or not any(mark in masked.lower() for mark in ("*", "•", "ending")):
            return Response({"detail": "Enter a masked destination only, such as a number ending in 1234. Do not submit a full account number."}, status=400)
        destination, _ = SellerPayoutDestination.objects.update_or_create(
            seller=seller,
            defaults={"method": method, "provider_name": provider, "masked_destination": masked},
        )
        return Response(_destination_data(destination), status=status.HTTP_200_OK)
