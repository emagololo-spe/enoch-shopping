from django.db import transaction
from django.utils import timezone

from catalog.models import Product
from payments.models import Payment
from .models import Order, StockReservation, StockReservationEvent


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
        product.stock_quantity += reservation.quantity
        product.save(update_fields=["stock_quantity", "updated_at"])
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
