from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from sellers.models import SellerProfile

from users.access_control import has_division_access

from .models import InventoryAdjustmentRequest, InventoryCountSubmission, Product, StockMovement


class SellerInventoryView(APIView):
    """Seller-scoped stock adjustment and movement history."""
    permission_classes = [IsAuthenticated]

    @staticmethod
    def _movement_payload(row):
        """Return the safe, stable response shape for an applied stock movement."""
        return {
            "id": row.pk,
            "product_id": row.product_id,
            "quantity_delta": row.quantity_delta,
            "quantity_before": row.quantity_before,
            "quantity_after": row.quantity_after,
            "reason": row.reason,
            "movement_type": row.movement_type,
            "source_reference": row.source_reference,
            "actor": row.actor.get_username(),
            "created_at": row.created_at,
        }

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
            "low_stock_threshold": product.low_stock_threshold,
            "is_low_stock": product.stock_quantity <= product.low_stock_threshold,
            "movements": [
                {
                    "id": row.pk,
                    "quantity_delta": row.quantity_delta,
                    "quantity_before": row.quantity_before,
                    "quantity_after": row.quantity_after,
                    "reason": row.reason,
                    "movement_type": row.movement_type,
                    "source_reference": row.source_reference,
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

        if "low_stock_threshold" in request.data:
            if set(request.data.keys()) != {"low_stock_threshold"}:
                return Response({"detail": "Threshold updates must be sent separately from stock adjustments."}, status=400)
            threshold = request.data.get("low_stock_threshold")
            if isinstance(threshold, bool) or not isinstance(threshold, int) or not 0 <= threshold <= 100000:
                return Response({"detail": "low_stock_threshold must be a whole number from 0 to 100000."}, status=400)
            try:
                product = Product.objects.get(pk=product_id, seller=seller)
            except Product.DoesNotExist:
                return Response({"detail": "Product not found."}, status=404)
            Product.objects.filter(pk=product.pk, seller=seller).update(low_stock_threshold=threshold)
            return Response({
                "product_id": product.pk,
                "low_stock_threshold": threshold,
                "available_stock": product.stock_quantity,
                "is_low_stock": product.stock_quantity <= threshold,
            })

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

        pending_request = InventoryAdjustmentRequest.objects.filter(idempotency_key=key).first()
        if pending_request:
            if (
                pending_request.actor_id != request.user.pk
                or pending_request.product_id != product_id
                or pending_request.quantity_delta != delta
                or pending_request.reason != reason.strip()
            ):
                return Response({"detail": "This idempotency key was already used for a different request."}, status=409)
            return Response(self._request_payload(pending_request), status=202 if pending_request.status == InventoryAdjustmentRequest.Status.PENDING else 200)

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

        if abs(delta) >= 50:
            try:
                product = Product.objects.get(pk=product_id, seller=seller)
            except Product.DoesNotExist:
                return Response({"detail": "Product not found."}, status=404)
            try:
                request_row = InventoryAdjustmentRequest.objects.create(
                    product=product,
                    actor=request.user,
                    quantity_delta=delta,
                    reason=reason.strip(),
                    idempotency_key=key,
                )
            except IntegrityError:
                request_row = InventoryAdjustmentRequest.objects.filter(idempotency_key=key).first()
                if not request_row:
                    return Response({"detail": "Could not register the adjustment request."}, status=409)
            from notifications.models import Notification
            Notification.objects.create(
                user=seller.user,
                title="Large stock adjustment awaiting review",
                message=f"Your adjustment request for {product.name} ({delta:+d} units) is awaiting Enock Shopping supervisor review. Stock has not changed yet.",
                kind="inventory",
                notification_type="system",
                related_id=product.pk,
                related_type="product",
            )
            return Response(self._request_payload(request_row), status=202)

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
                        movement_type=StockMovement.MovementType.SELLER_ADJUSTMENT,
                        source_reference=f"seller_adjustment:{key}",
                        idempotency_key=key,
                    )
                    if before > product.low_stock_threshold and after <= product.low_stock_threshold:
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
    def _request_payload(row):
        return {
            "request_id": row.pk,
            "product_id": row.product_id,
            "quantity_delta": row.quantity_delta,
            "reason": row.reason,
            "status": row.status,
            "created_at": row.created_at,
            "detail": "Large adjustments require supervisor approval. Stock has not changed yet.",
        }


class InventoryAdjustmentReviewView(APIView):
    """Shopping supervisor queue and maker/checker review endpoint."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not has_division_access(request.user, "shopping", "supervisor"):
            return Response({"detail": "Shopping supervisor access is required."}, status=403)
        rows = InventoryAdjustmentRequest.objects.filter(
            status=InventoryAdjustmentRequest.Status.PENDING
        ).select_related("product", "actor", "product__seller")[:100]
        return Response({
            "results": [{
                "request_id": row.pk,
                "product_id": row.product_id,
                "product_name": row.product.name,
                "seller": row.product.seller.store_name if row.product.seller_id else "Enock Shopping",
                "requested_by": row.actor.get_username(),
                "quantity_delta": row.quantity_delta,
                "reason": row.reason,
                "created_at": row.created_at,
            } for row in rows]
        })

    def post(self, request, request_id):
        if not has_division_access(request.user, "shopping", "supervisor"):
            return Response({"detail": "Shopping supervisor access is required."}, status=403)
        decision = request.data.get("decision")
        note = request.data.get("review_note")
        if decision not in {"approve", "reject"}:
            return Response({"detail": "Decision must be approve or reject."}, status=400)
        if not isinstance(note, str) or not 5 <= len(note.strip()) <= 500:
            return Response({"detail": "A review note between 5 and 500 characters is required."}, status=400)
        try:
            with transaction.atomic():
                row = InventoryAdjustmentRequest.objects.select_for_update().select_related(
                    "product", "actor", "product__seller"
                ).get(pk=request_id)
                if row.status != InventoryAdjustmentRequest.Status.PENDING:
                    return Response({"detail": "This request has already been reviewed."}, status=409)
                if row.actor_id == request.user.pk:
                    return Response({"detail": "You cannot review your own stock adjustment request."}, status=403)
                row.reviewed_by = request.user
                row.review_note = note.strip()
                row.reviewed_at = timezone.now()
                if decision == "reject":
                    row.status = InventoryAdjustmentRequest.Status.REJECTED
                    row.save(update_fields=["status", "reviewed_by", "review_note", "reviewed_at"])
                else:
                    product = Product.objects.select_for_update().get(pk=row.product_id)
                    before = product.stock_quantity
                    after = before + row.quantity_delta
                    if after < 0:
                        return Response({"detail": "Current stock makes this adjustment invalid. Reject or ask the seller to submit a new request."}, status=409)
                    product.stock_quantity = after
                    product.save(update_fields=["stock_quantity", "updated_at"])
                    StockMovement.objects.create(
                        product=product,
                        actor=row.actor,
                        quantity_delta=row.quantity_delta,
                        quantity_before=before,
                        quantity_after=after,
                        reason=f"Supervisor-approved: {row.reason}",
                        movement_type=StockMovement.MovementType.SELLER_ADJUSTMENT,
                        source_reference=f"adjustment_request:{row.pk}",
                        idempotency_key=row.idempotency_key,
                    )
                    row.status = InventoryAdjustmentRequest.Status.APPROVED
                    row.save(update_fields=["status", "reviewed_by", "review_note", "reviewed_at"])
                from notifications.models import Notification
                Notification.objects.create(
                    user=row.actor,
                    title="Stock adjustment request reviewed",
                    message=f"Your request for {row.product.name} was {row.status}. Review note: {row.review_note}",
                    kind="inventory",
                    notification_type="system",
                    related_id=row.product_id,
                    related_type="product",
                )
        except InventoryAdjustmentRequest.DoesNotExist:
            return Response({"detail": "Adjustment request not found."}, status=404)
        return Response({
            "request_id": row.pk,
            "status": row.status,
            "reviewed_at": row.reviewed_at,
        })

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


class SellerInventoryCountView(APIView):
    """Submit an available-stock count snapshot for independent review."""
    permission_classes = [IsAuthenticated]

    def post(self, request, product_id):
        try:
            seller = request.user.seller_profile
        except (AttributeError, SellerProfile.DoesNotExist):
            return Response({"detail": "A verified seller account is required."}, status=403)
        if seller.status != SellerProfile.Status.VERIFIED:
            return Response({"detail": "A verified seller account is required."}, status=403)

        counted = request.data.get("counted_available_quantity")
        reason = request.data.get("reason")
        if isinstance(counted, bool) or not isinstance(counted, int) or not 0 <= counted <= 100000:
            return Response({"detail": "counted_available_quantity must be a whole number from 0 to 100000."}, status=400)
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            return Response({"detail": "Provide a count reason between 5 and 500 characters."}, status=400)
        try:
            key = UUID(request.headers.get("Idempotency-Key", ""))
        except (TypeError, ValueError, AttributeError):
            return Response({"detail": "A valid UUID Idempotency-Key header is required."}, status=400)

        existing = InventoryCountSubmission.objects.filter(idempotency_key=key).first()
        if existing:
            if existing.actor_id != request.user.pk or existing.product_id != product_id or existing.counted_available_quantity != counted or existing.reason != reason.strip():
                return Response({"detail": "This idempotency key was already used for different count evidence."}, status=409)
            return Response(self._payload(existing), status=202 if existing.status == InventoryCountSubmission.Status.PENDING else 200)

        try:
            with transaction.atomic():
                product = Product.objects.select_for_update().get(pk=product_id, seller=seller)
                existing = InventoryCountSubmission.objects.filter(idempotency_key=key).first()
                if existing:
                    if existing.actor_id != request.user.pk or existing.product_id != product_id or existing.counted_available_quantity != counted or existing.reason != reason.strip():
                        return Response({"detail": "This idempotency key was already used for different count evidence."}, status=409)
                    return Response(self._payload(existing), status=202)
                if InventoryCountSubmission.objects.filter(product=product, status=InventoryCountSubmission.Status.PENDING).exists():
                    return Response({"detail": "A count is already awaiting review for this product."}, status=409)
                before = product.stock_quantity
                row = InventoryCountSubmission.objects.create(
                    product=product, actor=request.user,
                    system_available_quantity=before,
                    counted_available_quantity=counted,
                    variance=counted - before, reason=reason.strip(),
                    idempotency_key=key,
                )
        except Product.DoesNotExist:
            return Response({"detail": "Product not found."}, status=404)
        except IntegrityError:
            # A concurrent retry may have committed the same UUID after the
            # initial lookup. Return the original result only when the full
            # actor/product/payload matches; otherwise preserve conflict safety.
            existing = InventoryCountSubmission.objects.filter(idempotency_key=key).first()
            if existing:
                if (
                    existing.actor_id == request.user.pk
                    and existing.product_id == product_id
                    and existing.counted_available_quantity == counted
                    and existing.reason == reason.strip()
                ):
                    return Response(
                        self._payload(existing),
                        status=202 if existing.status == InventoryCountSubmission.Status.PENDING else 200,
                    )
                return Response({"detail": "This idempotency key was already used for different count evidence."}, status=409)
            return Response({"detail": "A count is already awaiting review for this product. Refresh and check count history."}, status=409)
        return Response(self._payload(row), status=202)

    @staticmethod
    def _payload(row):
        return {
            "count_id": row.pk, "product_id": row.product_id,
            "captured_system_available_quantity": row.system_available_quantity,
            "counted_available_quantity": row.counted_available_quantity,
            "variance": row.variance, "status": row.status,
            "reason": row.reason, "created_at": row.created_at,
            "detail": "Count is of available stock only; reserved orders are excluded. No stock changes until supervisor approval.",
        }


class InventoryCountReviewView(APIView):
    """Supervisor-only review; stale snapshots can never overwrite newer stock."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not has_division_access(request.user, "shopping", "supervisor"):
            return Response({"detail": "Shopping supervisor access is required."}, status=403)
        rows = InventoryCountSubmission.objects.filter(status=InventoryCountSubmission.Status.PENDING).select_related("product", "actor", "product__seller")[:100]
        return Response({"results": [{
            "count_id": row.pk, "product_id": row.product_id,
            "product_name": row.product.name,
            "seller": row.product.seller.store_name if row.product.seller_id else "Enock Shopping",
            "submitted_by": row.actor.get_username(),
            "captured_system_available_quantity": row.system_available_quantity,
            "counted_available_quantity": row.counted_available_quantity,
            "variance": row.variance, "reason": row.reason,
            "created_at": row.created_at,
        } for row in rows]})

    def post(self, request, count_id):
        if not has_division_access(request.user, "shopping", "supervisor"):
            return Response({"detail": "Shopping supervisor access is required."}, status=403)
        decision = request.data.get("decision")
        note = request.data.get("review_note")
        if decision not in {"approve", "reject"}:
            return Response({"detail": "Decision must be approve or reject."}, status=400)
        if not isinstance(note, str) or not 5 <= len(note.strip()) <= 500:
            return Response({"detail": "A review note between 5 and 500 characters is required."}, status=400)
        try:
            with transaction.atomic():
                row = InventoryCountSubmission.objects.select_for_update().get(pk=count_id)
                if row.status != InventoryCountSubmission.Status.PENDING:
                    return Response({"detail": "This count has already been reviewed."}, status=409)
                if row.actor_id == request.user.pk:
                    return Response({"detail": "You cannot review your own inventory count."}, status=403)
                product = Product.objects.select_for_update().get(pk=row.product_id)
                row.reviewed_by = request.user
                row.review_note = note.strip()
                row.reviewed_at = timezone.now()
                if decision == "reject":
                    row.status = InventoryCountSubmission.Status.REJECTED
                elif product.stock_quantity != row.system_available_quantity:
                    row.status = InventoryCountSubmission.Status.STALE
                    row.review_note = f"{note.strip()} Current stock changed since count; recount required."[:500]
                else:
                    if row.variance:
                        after = product.stock_quantity + row.variance
                        if after < 0:
                            row.status = InventoryCountSubmission.Status.STALE
                            row.review_note = f"{note.strip()} Recount required; adjustment would make stock negative."[:500]
                        else:
                            before = product.stock_quantity
                            product.stock_quantity = after
                            product.save(update_fields=["stock_quantity", "updated_at"])
                            StockMovement.objects.create(
                                product=product, actor=row.actor,
                                quantity_delta=row.variance,
                                quantity_before=before, quantity_after=after,
                                reason=f"Approved inventory count #{row.pk}: {row.reason}",
                                movement_type=StockMovement.MovementType.COUNT_RECONCILIATION,
                                source_reference=f"inventory_count:{row.pk}",
                                idempotency_key=row.idempotency_key,
                            )
                            row.status = InventoryCountSubmission.Status.APPROVED
                    else:
                        row.status = InventoryCountSubmission.Status.APPROVED
                row.save(update_fields=["status", "reviewed_by", "review_note", "reviewed_at"])
                from notifications.models import Notification
                Notification.objects.create(
                    user=row.actor,
                    title="Inventory count reviewed",
                    message=f"Your count for {product.name} was {row.status}. {row.review_note}",
                    kind="inventory", notification_type="system",
                    related_id=product.pk, related_type="product",
                )
        except InventoryCountSubmission.DoesNotExist:
            return Response({"detail": "Inventory count not found."}, status=404)
        return Response({"count_id": row.pk, "status": row.status, "reviewed_at": row.reviewed_at})
