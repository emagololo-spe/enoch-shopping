from django.db import transaction
from django.utils import timezone

from catalog.models import Product, StockMovement
from payments.models import Payment
from .models import Order, StockReservation, StockReservationEvent
from shipping.models import Shipment, ShipmentEvent


ONLINE_METHODS = {"mtn_momo", "airtel_money", "card"}


@transaction.atomic
def consume_order_reservations(order):
    """Mark held stock as consumed after verified payment; never change stock here."""
    locked_order = Order.objects.select_for_update().get(pk=order.pk)
    reservations = list(
        StockReservation.objects.select_for_update()
        .filter(order_item__order=locked_order, state=StockReservation.State.ACTIVE)
        .order_by("pk")
    )
    now = timezone.now()
    for reservation in reservations:
        reservation.state = StockReservation.State.CONSUMED
        reservation.consumed_at = now
        reservation.save(update_fields=["state", "consumed_at", "updated_at"])
        StockReservationEvent.objects.create(
            reservation=reservation,
            event_type=StockReservationEvent.EventType.CONSUMED,
            reason="Verified payment confirmed; allocated stock retained by the order.",
        )
    return len(reservations)


@transaction.atomic
def release_order_reservations(order_id, reason, now=None, require_expired=False):
    """Release eligible unpaid online stock once; uncertain provider attempts are never released."""
    now = now or timezone.now()
    # Keep the same lock order as payment confirmation (payment, then order).
    # This prevents an expiry worker from restoring stock while a successful
    # provider verification is waiting to mark the order paid.
    payment = Payment.objects.select_for_update().filter(order_id=order_id).first()
    order = Order.objects.select_for_update().filter(pk=order_id).first()
    if order is None or order.status != Order.Status.PENDING:
        return 0
    if order.payment_method not in ONLINE_METHODS:
        return 0
    if payment is None:
        # Payment initialization also locks the order. Re-check after acquiring
        # that lock so a just-created attempt is not mistaken for no attempt.
        payment = Payment.objects.select_for_update().filter(order_id=order_id).first()
    if payment is not None and payment.status != Payment.Status.FAILED:
        # CREATED, PENDING, SUCCEEDED and REFUNDED all require reconciliation/review.
        return 0
    if require_expired and not StockReservation.objects.filter(
        order_item__order=order,
        state=StockReservation.State.ACTIVE,
        expires_at__lte=now,
    ).exists():
        return 0

    reservations = list(
        StockReservation.objects.select_for_update()
        .filter(order_item__order=order, state=StockReservation.State.ACTIVE)
        .select_related("order_item")
        .order_by("pk")
    )
    if not reservations:
        return 0

    released = 0
    for reservation in reservations:
        if require_expired and (reservation.expires_at is None or reservation.expires_at > now):
            continue
        product = Product.objects.select_for_update().get(
            pk=reservation.order_item.product_id
        )
        before_available = product.stock_quantity
        product.stock_quantity += reservation.quantity
        product.save(update_fields=["stock_quantity", "updated_at"])
        StockMovement.objects.create(
            product=product, actor=order.user,
            quantity_delta=reservation.quantity,
            quantity_before=before_available,
            quantity_after=product.stock_quantity,
            reason=f"Released reservation for order #{order.pk}: {reason[:180]}",
            movement_type=StockMovement.MovementType.RESERVATION_RELEASED,
            source_reference=f"order_item:{reservation.order_item_id}",
        )
        reservation.state = StockReservation.State.RELEASED
        reservation.released_at = now
        reservation.release_reason = reason[:80]
        reservation.save(update_fields=[
            "state", "released_at", "release_reason", "updated_at"
        ])
        StockReservationEvent.objects.create(
            reservation=reservation,
            event_type=StockReservationEvent.EventType.RELEASED,
            reason=reason[:160],
        )
        released += 1

    if released:
        # A single failed/no-attempt order is cancelled only when all active
        # reservations have been released. COD and ambiguous payments are excluded.
        still_active = StockReservation.objects.filter(
            order_item__order=order, state=StockReservation.State.ACTIVE
        ).exists()
        if not still_active:
            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status", "updated_at"])
    return released


def expire_stock_reservations(now=None):
    now = now or timezone.now()
    order_ids = list(
        StockReservation.objects.filter(
            state=StockReservation.State.ACTIVE,
            expires_at__lte=now,
            order_item__order__status=Order.Status.PENDING,
            order_item__order__payment_method__in=ONLINE_METHODS,
        ).values_list("order_item__order_id", flat=True).distinct().order_by("order_item__order_id")
    )
    released = 0
    for order_id in order_ids:
        released += release_order_reservations(
            order_id,
            reason="online_reservation_expired",
            now=now,
            require_expired=True,
        )
    return released


@transaction.atomic
def cancel_pending_order(order_id):
    """Cancel a customer's still-pending order and restore every held unit once.

    Ambiguous or successful online payment attempts are deliberately blocked.
    Shipment cancellation is permitted only before carrier pickup.
    """
    # Match payment verification's lock order to prevent a late verified payment
    # racing with customer cancellation.
    payment = Payment.objects.select_for_update().filter(order_id=order_id).first()
    order = Order.objects.select_for_update().filter(pk=order_id).first()
    if order is None:
        raise ValueError("Order not found.")
    if payment is None:
        # Payment initialization holds the order lock while creating its row.
        # Re-query after obtaining that lock to avoid racing a new attempt.
        payment = Payment.objects.select_for_update().filter(order_id=order_id).first()
    if order.status != Order.Status.PENDING:
        raise ValueError("Only pending orders can be cancelled. Contact support for an order already being fulfilled.")
    if payment is not None and payment.status != Payment.Status.FAILED:
        raise ValueError("A payment attempt exists and its outcome is not confirmed failed. Contact support before cancelling.")
    if payment is not None and payment.status == Payment.Status.FAILED:
        # The provider-confirmed terminal failure is safe to release.
        pass

    shipment = Shipment.objects.select_for_update().filter(order=order).first()
    if shipment and shipment.status != Shipment.Status.PENDING:
        raise ValueError("The shipment has entered fulfilment. Contact support to arrange a return or delivery exception.")

    reservations = list(
        StockReservation.objects.select_for_update()
        .filter(order_item__order=order)
        .select_related("order_item")
        .order_by("order_item__product_id", "pk")
    )
    expected_items = order.items.count()
    if not reservations or len(reservations) != expected_items:
        raise ValueError("This order does not have a complete stock reservation record. Support review is required.")
    if any(item.state != StockReservation.State.ACTIVE for item in reservations):
        raise ValueError("Stock reservation state requires support review; no stock was changed.")

    products = {}
    for reservation in reservations:
        product_id = reservation.order_item.product_id
        if product_id not in products:
            products[product_id] = Product.objects.select_for_update().get(pk=product_id)

    now = timezone.now()
    for reservation in reservations:
        product = products[reservation.order_item.product_id]
        before_available = product.stock_quantity
        product.stock_quantity += reservation.quantity
        product.save(update_fields=["stock_quantity", "updated_at"])
        StockMovement.objects.create(
            product=product, actor=order.user,
            quantity_delta=reservation.quantity,
            quantity_before=before_available,
            quantity_after=product.stock_quantity,
            reason=f"Released reservation for cancelled order #{order.pk}.",
            movement_type=StockMovement.MovementType.RESERVATION_RELEASED,
            source_reference=f"order_item:{reservation.order_item_id}",
        )
        reservation.state = StockReservation.State.RELEASED
        reservation.released_at = now
        reservation.release_reason = "customer_order_cancellation"
        reservation.save(update_fields=[
            "state", "released_at", "release_reason", "updated_at"
        ])
        StockReservationEvent.objects.create(
            reservation=reservation,
            event_type=StockReservationEvent.EventType.RELEASED,
            reason="Customer cancelled pending order before fulfilment.",
        )

    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    if shipment:
        shipment.status = Shipment.Status.CANCELLED
        shipment.save(update_fields=["status", "updated_at"])
        ShipmentEvent.objects.create(
            shipment=shipment,
            event_type=ShipmentEvent.EventType.CANCELLED,
            title="Order cancelled",
            description="The pending order was cancelled before carrier pickup.",
            location="",
        )
    return len(reservations)
