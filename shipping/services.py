from django.db import transaction
from django.utils import timezone

from orders.models import Order
from orders.stock import consume_order_reservations

from .models import Shipment, ShipmentEvent


ALLOWED_TRANSITIONS = {
    Shipment.Status.PENDING: {Shipment.Status.PROCESSING},
    Shipment.Status.PROCESSING: {Shipment.Status.PICKED_UP},
    Shipment.Status.PICKED_UP: {Shipment.Status.IN_TRANSIT},
    Shipment.Status.IN_TRANSIT: {Shipment.Status.OUT_FOR_DELIVERY},
    Shipment.Status.OUT_FOR_DELIVERY: {Shipment.Status.DELIVERED},
}

EVENT_FOR_STATUS = {
    Shipment.Status.PROCESSING: (ShipmentEvent.EventType.PROCESSING, "Fulfilment started"),
    Shipment.Status.PICKED_UP: (ShipmentEvent.EventType.PICKED_UP, "Shipment picked up"),
    Shipment.Status.IN_TRANSIT: (ShipmentEvent.EventType.DEPARTURE, "Shipment in transit"),
    Shipment.Status.OUT_FOR_DELIVERY: (ShipmentEvent.EventType.OUT_FOR_DELIVERY, "Out for delivery"),
    Shipment.Status.DELIVERED: (ShipmentEvent.EventType.DELIVERED, "Delivery confirmed"),
}


@transaction.atomic
def transition_shipment(shipment_id, new_status, actor, note=""):
    """Apply one legal staff fulfilment transition and synchronize the order."""
    shipment_ref = Shipment.objects.only("order_id").get(pk=shipment_id)
    order = Order.objects.select_for_update().get(pk=shipment_ref.order_id)
    shipment = Shipment.objects.select_for_update().get(pk=shipment_id)

    if new_status not in dict(Shipment.Status.choices):
        raise ValueError("Unknown shipment status.")
    if new_status not in ALLOWED_TRANSITIONS.get(shipment.status, set()):
        raise ValueError(
            f"Invalid transition from {shipment.status} to {new_status}."
        )
    if new_status == Shipment.Status.PICKED_UP:
        from .models import SellerItemFulfilment
        outstanding_seller_items = SellerItemFulfilment.objects.select_for_update().filter(
            order_item__order=order
        ).exclude(status=SellerItemFulfilment.Status.HANDED_OVER)
        if outstanding_seller_items.exists():
            raise ValueError("Every seller-owned order item must be handed over before carrier pickup.")
    if order.status in {Order.Status.CANCELLED, Order.Status.REFUND_REQUESTED, Order.Status.REFUNDED}:
        raise ValueError("Cancelled or refund-review orders cannot enter fulfilment.")
    if new_status == Shipment.Status.PROCESSING and order.status not in {
        Order.Status.PENDING, Order.Status.PAID
    }:
        raise ValueError("Only pending COD or paid orders can enter processing.")
    if (
        new_status == Shipment.Status.PROCESSING
        and order.status == Order.Status.PENDING
        and order.payment_method != "cash_on_delivery"
    ):
        raise ValueError("An online order must be paid before fulfilment can start.")
    if new_status == Shipment.Status.DELIVERED and order.status not in {
        Order.Status.PENDING, Order.Status.PAID, Order.Status.PROCESSING, Order.Status.SHIPPED
    }:
        raise ValueError("This order is not eligible for delivery confirmation.")

    shipment.status = new_status
    update_fields = ["status", "updated_at"]
    if new_status == Shipment.Status.DELIVERED:
        shipment.actual_delivery_date = timezone.localdate()
        update_fields.append("actual_delivery_date")
    shipment.save(update_fields=update_fields)

    if new_status == Shipment.Status.PROCESSING:
        order.status = Order.Status.PROCESSING
    elif new_status in {
        Shipment.Status.PICKED_UP, Shipment.Status.IN_TRANSIT,
        Shipment.Status.OUT_FOR_DELIVERY,
    }:
        order.status = Order.Status.SHIPPED
    elif new_status == Shipment.Status.DELIVERED:
        order.status = Order.Status.DELIVERED
    order.save(update_fields=["status", "updated_at"])

    event_type, title = EVENT_FOR_STATUS[new_status]
    ShipmentEvent.objects.create(
        shipment=shipment,
        event_type=event_type,
        title=title,
        description=(note or "Fulfilment status updated by authorised staff.")[:2000],
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )

    if new_status == Shipment.Status.DELIVERED:
        consume_order_reservations(order)
        if order.payment_method == "cash_on_delivery":
            from commissions.models import CommissionEntry
            from commissions.services import record_order_commissions
            record_order_commissions(
                order=order,
                eligibility_event=CommissionEntry.EligibilityEvent.COD_DELIVERED,
            )

    return shipment


SELLER_ITEM_TRANSITIONS = {
    "pending": {"accepted"},
    "accepted": {"preparing"},
    "preparing": {"ready"},
    "ready": {"handed_over"},
}


@transaction.atomic
def transition_seller_item_fulfilment(fulfilment_id, seller, new_status, actor, note=""):
    """Let a verified seller advance only their own order item to handover."""
    from sellers.models import SellerProfile
    from .models import SellerItemFulfilment, SellerItemFulfilmentEvent

    reference = SellerItemFulfilment.objects.only("order_item__order_id").get(pk=fulfilment_id)
    order_id = reference.order_item.order_id
    order = Order.objects.select_for_update().get(pk=order_id)
    fulfilment = SellerItemFulfilment.objects.select_for_update().select_related(
        "seller", "order_item__product"
    ).get(pk=fulfilment_id)

    if fulfilment.seller_id != seller.pk:
        raise ValueError("This fulfilment item does not belong to your seller account.")
    if seller.status != SellerProfile.Status.VERIFIED:
        raise ValueError("Only verified sellers can update fulfilment items.")
    if order.status in {Order.Status.CANCELLED, Order.Status.REFUND_REQUESTED, Order.Status.REFUNDED}:
        raise ValueError("Cancelled or refund-review orders cannot be prepared.")
    if order.status == Order.Status.PENDING and order.payment_method != "cash_on_delivery":
        raise ValueError("An online order must be paid before seller preparation can start.")
    if order.status not in {
        Order.Status.PENDING, Order.Status.PAID, Order.Status.PROCESSING, Order.Status.SHIPPED
    }:
        raise ValueError("This order is not eligible for seller preparation.")

    allowed = SELLER_ITEM_TRANSITIONS.get(fulfilment.status, set())
    if new_status not in allowed:
        raise ValueError(f"Invalid seller item transition from {fulfilment.status} to {new_status}.")
    previous = fulfilment.status
    fulfilment.status = new_status
    fulfilment.save(update_fields=["status", "updated_at"])
    SellerItemFulfilmentEvent.objects.create(
        fulfilment=fulfilment,
        previous_status=previous,
        new_status=new_status,
        actor=actor,
        note=(note or "Seller fulfilment status updated.")[:500],
    )
    from notifications.services import create_notification
    product_name = fulfilment.order_item.product_name
    status_messages = {
        "accepted": ("Seller accepted your item", "Your seller has accepted " + product_name + " for preparation."),
        "preparing": ("Your item is being prepared", product_name + " is now being prepared by the seller."),
        "ready": ("Your item is ready for handover", product_name + " is ready for the delivery team to collect."),
        "handed_over": ("Your item was handed to delivery", product_name + " has been handed over to the fulfilment team."),
    }
    notification_title, notification_message = status_messages[new_status]
    create_notification(
        order.user, notification_title,
        notification_message + " Order #" + str(order.pk) + ".",
        notification_type="order", related_id=order.pk, related_type="order",
    )
    return fulfilment
