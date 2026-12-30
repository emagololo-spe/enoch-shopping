from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from sellers.models import SellerProfile, SellerPayoutDestination
from shipping.models import CourierPayoutDestination
from .models import FinanceAuditEvent
from .permissions import ETGFinancePermission


class _PayoutDestinationVerificationBase(APIView):
    permission_classes = [ETGFinancePermission]
    etg_sensitive_action = True

    def _verify(self, request, destination, entity_type):
        if destination.status != destination.Status.PENDING:
            return Response({"detail": "Only pending payout destinations can be verified."}, status=409)
        raw_recipient_reference = request.data.get("provider_recipient_reference")
        raw_evidence_reference = request.data.get("verification_evidence_reference")
        if not isinstance(raw_recipient_reference, str) or not isinstance(raw_evidence_reference, str):
            return Response({"detail": "Provider recipient and verification evidence references must be text."}, status=400)
        if any(ord(character) < 32 or ord(character) == 127 for value in (raw_recipient_reference, raw_evidence_reference) for character in value):
            return Response({"detail": "Provider recipient and verification evidence references cannot contain control characters."}, status=400)
        recipient_reference = raw_recipient_reference.strip()
        evidence_reference = raw_evidence_reference.strip()
        for label, value in (
            ("Provider recipient reference", recipient_reference),
            ("Verification evidence reference", evidence_reference),
        ):
            if not value or len(value) > 180:
                return Response({"detail": f"{label} must contain 1–180 characters."}, status=400)
            if any(ord(character) < 32 or ord(character) == 127 for character in value):
                return Response({"detail": f"{label} cannot contain control characters."}, status=400)
        if recipient_reference.isdigit():
            return Response({"detail": "Do not store a raw phone or bank account number as the provider recipient reference."}, status=400)
        destination.provider_recipient_reference = recipient_reference
        destination.verification_evidence_reference = evidence_reference
        destination.status = destination.Status.VERIFIED
        destination.verified_by = request.user
        destination.verified_at = timezone.now()
        destination.save(update_fields=[
            "provider_recipient_reference", "verification_evidence_reference",
            "status", "verified_by", "verified_at", "updated_at",
        ])
        FinanceAuditEvent.objects.create(
            entity_type=entity_type, object_id=destination.pk, action="verified",
            actor=request.user,
            note="Payout recipient verification recorded by Finance.",
            metadata={
                "provider_name": destination.provider_name,
                "masked_destination": destination.masked_destination,
                "method": destination.method,
                "evidence_reference": evidence_reference,
            },
        )
        return Response({
            "id": destination.pk, "status": destination.status,
            "method": destination.method, "provider_name": destination.provider_name,
            "masked_destination": destination.masked_destination,
            "verified_at": destination.verified_at,
            "verified_by": request.user.username,
        }, status=status.HTTP_200_OK)


class VerifySellerPayoutDestinationView(_PayoutDestinationVerificationBase):
    @transaction.atomic
    def post(self, request, seller_id):
        destination = SellerPayoutDestination.objects.select_for_update().filter(
            seller_id=seller_id
        ).select_related("seller__user").first()
        if destination is None:
            return Response({"detail": "Seller payout destination not found."}, status=404)
        if destination.seller.user_id == request.user.pk:
            return Response({"detail": "A seller cannot verify their own payout destination."}, status=403)
        return self._verify(request, destination, "seller_payout_destination")


class VerifyCourierPayoutDestinationView(_PayoutDestinationVerificationBase):
    @transaction.atomic
    def post(self, request, user_id):
        destination = CourierPayoutDestination.objects.select_for_update().filter(
            user_id=user_id
        ).first()
        if destination is None:
            return Response({"detail": "Courier payout destination not found."}, status=404)
        if destination.user_id == request.user.pk:
            return Response({"detail": "A courier cannot verify their own payout destination."}, status=403)
        return self._verify(request, destination, "courier_payout_destination")
