from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Sum
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from commissions.models import CommissionEntry
from orders.models import Order
from .models import SellerProfile, SellerPayout, SellerPayoutEvent, SellerPayoutDestination
from .payout_serializers import SellerPayoutSerializer


class SellerPayoutListCreateView(APIView):
    """Seller-owned payout requests with idempotency and balance reservation."""
    permission_classes = [permissions.IsAuthenticated]

    def get_seller(self):
        try:
            return SellerProfile.objects.get(user=self.request.user)
        except SellerProfile.DoesNotExist:
            return None

    def get(self, request):
        seller = self.get_seller()
        if seller is None:
            return Response({"detail": "Create a seller profile first."}, status=400)
        records = SellerPayout.objects.filter(seller=seller).prefetch_related("events").order_by("-created_at")
        return Response(SellerPayoutSerializer(records, many=True).data)

    @transaction.atomic
    def post(self, request):
        seller = self.get_seller()
        if seller is None:
            return Response({"detail": "Create a seller profile first."}, status=400)
        key = request.headers.get("Idempotency-Key", "").strip()
        if not key or len(key) > 100:
            return Response({"detail": "Provide an Idempotency-Key header (maximum 100 characters)."}, status=400)

        # Validate malformed amounts/currencies before requiring a verified destination,
        # so clients receive useful field errors rather than a misleading profile error.
        try:
            preliminary_amount = Decimal(str(request.data.get("amount", "")))
            if not preliminary_amount.is_finite() or preliminary_amount <= 0:
                return Response({"detail": "Amount must be a finite positive monetary value."}, status=400)
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "Enter a valid payout amount."}, status=400)
        preliminary_currency = str(request.data.get("currency", seller.default_currency)).strip()
        if (
            len(preliminary_currency) != 3
            or not preliminary_currency.isascii()
            or not preliminary_currency.isalpha()
            or preliminary_currency != preliminary_currency.upper()
        ):
            return Response({"detail": "Currency must be an uppercase three-letter code."}, status=400)

        # Lock the seller row so concurrent requests cannot reserve the same balance.
        seller = SellerProfile.objects.select_for_update().get(pk=seller.pk)
        destination_profile = SellerPayoutDestination.objects.select_for_update().filter(
            seller=seller, status=SellerPayoutDestination.Status.VERIFIED
        ).first()
        if destination_profile is None:
            return Response({"detail": "Register a payout destination and wait for Finance verification before requesting settlement."}, status=409)
        if "payout_method" in request.data or "destination_reference" in request.data:
            return Response({"detail": "Payout destination is selected from your Finance-verified profile, not from payout request data."}, status=400)

        existing = SellerPayout.objects.filter(idempotency_key=key).first()
        if existing:
            if existing.seller_id != seller.pk:
                return Response({"detail": "Idempotency key already belongs to another request."}, status=409)
            requested_currency = str(request.data.get("currency", seller.default_currency)).strip()
            try:
                raw_requested_amount = Decimal(str(request.data.get("amount", "")))
                requested_amount = (
                    raw_requested_amount.quantize(Decimal("0.01"))
                    if raw_requested_amount.is_finite() else None
                )
            except (InvalidOperation, TypeError, ValueError):
                requested_amount = None
            if (
                len(requested_currency) != 3
                or not requested_currency.isascii()
                or not requested_currency.isalpha()
                or requested_currency != requested_currency.upper()
            ):
                return Response({"detail": "Currency must be an uppercase three-letter code."}, status=400)
            if (
                requested_amount != existing.amount
                or requested_currency != existing.currency
                or destination_profile.method != existing.payout_method
                or destination_profile.masked_destination != existing.destination_reference
                or destination_profile.verified_at != existing.destination_verified_at
            ):
                return Response({"detail": "This Idempotency-Key was already used with different request details."}, status=409)
            return Response(SellerPayoutSerializer(existing).data, status=200)

        try:
            raw_amount = Decimal(str(request.data.get("amount", "")))
            if not raw_amount.is_finite():
                return Response({"detail": "Amount must be a finite positive monetary value."}, status=400)
            amount = raw_amount.quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "Enter a valid payout amount."}, status=400)
        currency = str(request.data.get("currency", seller.default_currency)).strip()
        method = destination_profile.method
        destination = destination_profile.masked_destination
        if not amount.is_finite() or amount <= 0:
            return Response({"detail": "Amount must be a finite positive monetary value."}, status=400)
        if (
            len(currency) != 3
            or not currency.isascii()
            or not currency.isalpha()
            or currency != currency.upper()
        ):
            return Response({"detail": "Currency must be an uppercase three-letter code."}, status=400)
        if not method or len(method) > 32 or len(destination) > 180:
            return Response({"detail": "Invalid payout method or destination reference."}, status=400)
        if seller.status != SellerProfile.Status.VERIFIED:
            return Response({"detail": "Only verified sellers can request payouts."}, status=403)

        # Lock the eligible commission rows as well as the seller row. Refund
        # adjustments lock the same commission rows, preventing a payout request
        # from racing a confirmed refund reversal.
        eligible_entries = list(
            CommissionEntry.objects.select_for_update().filter(
                seller=seller, status=CommissionEntry.Status.APPROVED, currency=currency,
                order_item__order__status=Order.Status.DELIVERED,
            )
        )
        entry_ids = [entry.pk for entry in eligible_entries]
        earned = sum((entry.seller_net_amount for entry in eligible_entries), Decimal("0.00"))
        reversed_amount = Decimal("0.00")
        if entry_ids:
            from commissions.models import RefundAdjustment
            reversed_amount = RefundAdjustment.objects.filter(
                commission_entry_id__in=entry_ids
            ).aggregate(total=Sum("seller_net_reversal_amount"))["total"] or Decimal("0.00")
        earned -= reversed_amount
        reserved = SellerPayout.objects.filter(
            seller=seller, currency=currency,
            status__in=[SellerPayout.Status.PENDING, SellerPayout.Status.PROCESSING, SellerPayout.Status.PAID],
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        available = earned - reserved
        if amount > available:
            return Response({
                "detail": "Requested amount exceeds the available approved commission balance.",
                "available_balance": str(max(available, Decimal("0.00"))),
                "currency": currency,
            }, status=400)

        payout = SellerPayout.objects.create(
            seller=seller, amount=amount, currency=currency,
            payout_method=method, destination_reference=destination,
            destination_verified_at=destination_profile.verified_at,
            idempotency_key=key,
        )
        SellerPayoutEvent.objects.create(
            payout=payout,
            event_type=SellerPayoutEvent.EventType.REQUESTED,
            new_status=SellerPayout.Status.PENDING,
            actor=request.user,
            note="Seller payout request submitted.",
        )
        return Response(SellerPayoutSerializer(payout).data, status=status.HTTP_201_CREATED)
