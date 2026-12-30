from uuid import UUID

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from sellers.models import SellerProfile

from .models import Product, StockMovement


class SellerInventoryView(APIView):
    """Seller-scoped stock adjustment and movement history."""
    permission_classes = [IsAuthenticated]

    def _seller(self, request):
        try:
            seller = request.user.seller_profile
        except (AttributeError, SellerProfile.DoesNotExist):
            return None
        if seller.status != SellerProfile.Status.VERIFIED:
            return None
        return seller

    def get(self, request, product_id):
        seller = self._seller(request)
        if seller is None:
            return Response({"detail": "A verified seller account is required."}, status=403)
        product = Product.objects.filter(pk=product_id, seller=seller).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=404)
        movements = StockMovement.objects.filter(product=product).select_related("actor")[:50]
        return Response({
            "product_id": product.pk,
            "available_stock": product.stock_quantity,
            "movements": [
                {
                    "id": row.pk,
                    "quantity_delta": row.quantity_delta,
                    "quantity_before": row.quantity_before,
                    "quantity_after": row.quantity_after,
                    "reason": row.reason,
                    "actor": row.actor.get_username(),
                    "created_at": row.created_at,
                }
                for row in movements
            ],
        })

    def post(self, request, product_id):
        seller = self._seller(request)
        if seller is None:
            return Response({"detail": "A verified seller account is required."}, status=403)

        delta = request.data.get("quantity_delta")
        reason = request.data.get("reason")
        key_value = request.headers.get("Idempotency-Key", "")
        if isinstance(delta, bool) or not isinstance(delta, int):
            return Response({"detail": "quantity_delta must be a whole integer."}, status=400)
        if delta == 0 or abs(delta) > 100000:
            return Response({"detail": "Adjustment must be between -100000 and 100000, excluding zero."}, status=400)
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 300:
            return Response({"detail": "Provide a reason between 5 and 300 characters."}, status=400)
        try:
            key = UUID(key_value)
        except (TypeError, ValueError, AttributeError):
            return Response({"detail": "A valid UUID Idempotency-Key header is required."}, status=400)

        existing = StockMovement.objects.filter(idempotency_key=key).first()
        if existing:
            if (
                existing.actor_id != request.user.pk
                or existing.product_id != product_id
                or existing.quantity_delta != delta
                or existing.reason != reason.strip()
            ):
                return Response({"detail": "This idempotency key was already used for a different request."}, status=409)
            return Response(self._movement_payload(existing), status=200)

        try:
            with transaction.atomic():
                product = Product.objects.select_for_update().select_related("seller").get(
                    pk=product_id, seller=seller
                )
                # Recheck after taking the product lock so concurrent retries on
                # the same product cannot apply the same idempotency key twice.
                existing = StockMovement.objects.filter(idempotency_key=key).first()
                if existing:
                    if (
                        existing.actor_id != request.user.pk
                        or existing.product_id != product_id
                        or existing.quantity_delta != delta
                        or existing.reason != reason.strip()
                    ):
                        return Response({"detail": "This idempotency key was already used for a different request."}, status=409)
                    movement = existing
                    replayed = True
                else:
                    replayed = False
                before = product.stock_quantity
                after = before + delta
                if replayed:
                    pass
                elif after < 0:
                    return Response(
                        {"detail": "This adjustment would make available stock negative. Existing order reservations cannot be reduced."},
                        status=409,
                    )
                else:
                    product.stock_quantity = after
                    product.save(update_fields=["stock_quantity", "updated_at"])
                    movement = StockMovement.objects.create(
                        product=product,
                        actor=request.user,
                        quantity_delta=delta,
                        quantity_before=before,
                        quantity_after=after,
                        reason=reason.strip(),
                        idempotency_key=key,
                    )
                    if before > 5 and after <= 5:
                        from notifications.models import Notification
                        Notification.objects.create(
                            user=seller.user,
                            title="Your product is running low",
                            message=f"{product.name} now has {after} available unit(s). Review stock before accepting more orders.",
                            kind="inventory",
                            notification_type="system",
                            related_id=product.pk,
                            related_type="product",
                        )
                if replayed:
                    return Response(self._movement_payload(movement), status=200)
                # The transaction commits the balance and movement together.
                

        except Product.DoesNotExist:
            return Response({"detail": "Product not found."}, status=404)
        except IntegrityError:
            # A concurrent request may claim the same UUID on another product.
            # The unique database constraint decides the winner; never apply twice.
            existing = StockMovement.objects.filter(idempotency_key=key).first()
            if existing and (
                existing.actor_id == request.user.pk
                and existing.product_id == product_id
                and existing.quantity_delta == delta
                and existing.reason == reason.strip()
            ):
                return Response(self._movement_payload(existing), status=200)
            return Response({"detail": "This idempotency key has already been used."}, status=409)
        return Response(self._movement_payload(movement), status=201)

    @staticmethod
    def _movement_payload(row):
        return {
            "id": row.pk,
            "product_id": row.product_id,
            "quantity_delta": row.quantity_delta,
            "quantity_before": row.quantity_before,
            "quantity_after": row.quantity_after,
            "reason": row.reason,
            "created_at": row.created_at,
        }
