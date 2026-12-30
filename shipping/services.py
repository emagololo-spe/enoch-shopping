from datetime import timedelta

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
def transition_shipment(shipment_id, new_status, actor, note="", delivery_proof=None):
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
    if new_status == Shipment.Status.DELIVERED:
        if not isinstance(delivery_proof, dict):
            raise ValueError("Delivery confirmation requires recipient_name and method.")
        from .models import (
            DeliveryProof, ShipmentVerificationChallenge, ShipmentVerificationEvent,
        )
        verified_customer_checkpoint = ShipmentVerificationEvent.objects.filter(
            challenge__shipment=shipment,
            challenge__purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            challenge__consumed_at__isnull=False,
            result="verified",
            created_at__gte=timezone.now() - timedelta(minutes=15),
        ).exists()
        if not verified_customer_checkpoint:
            raise ValueError(
                "Customer delivery QR and shipment-specific OTP must be verified before delivery can be completed."
            )
        recipient_name = delivery_proof.get("recipient_name", "")
        method = delivery_proof.get("method", "")
        delivery_note = delivery_proof.get("delivery_note", "")
        if not isinstance(recipient_name, str) or not isinstance(method, str) or not isinstance(delivery_note, str):
            raise ValueError("Delivery proof fields must be plain text.")
        recipient_name = recipient_name.strip()
        method = method.strip()
        delivery_note = delivery_note.strip()
        if not recipient_name or len(recipient_name) > 120:
            raise ValueError("recipient_name must contain 1 to 120 characters.")
        if any(ord(char) < 32 or ord(char) == 127 for char in recipient_name):
            raise ValueError("recipient_name contains invalid control characters.")
        if method not in DeliveryProof.Method.values:
            raise ValueError("A valid delivery method is required.")
        if len(delivery_note) > 1000:
            raise ValueError("delivery_note cannot exceed 1000 characters.")
        if any(ord(char) < 32 and char not in "\\t\\n" or ord(char) == 127 for char in delivery_note):
            raise ValueError("delivery_note contains invalid control characters.")
        if DeliveryProof.objects.filter(shipment=shipment).exists():
            raise ValueError("Delivery proof has already been recorded.")
    if new_status == Shipment.Status.DELIVERED and order.status not in {
        Order.Status.PENDING, Order.Status.PAID, Order.Status.PROCESSING, Order.Status.SHIPPED
    }:
        raise ValueError("This order is not eligible for delivery confirmation.")

    shipment.status = new_status
    update_fields = ["status", "updated_at"]
    if new_status == Shipment.Status.DELIVERED:
        DeliveryProof.objects.create(
            shipment=shipment,
            recipient_name=recipient_name,
            method=method,
            delivery_note=delivery_note,
            recorded_by=actor,
        )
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

    # Notify the customer of each meaningful fulfilment milestone. Keep
    # internal notes, exact locations and GPS coordinates out of notifications.
    customer_updates = {
        Shipment.Status.PROCESSING: (
            "Your order is being prepared",
            f"Order #{order.pk} is being prepared and has entered fulfilment.",
        ),
        Shipment.Status.PICKED_UP: (
            "Your order has been collected",
            f"Order #{order.pk} has been handed to the delivery team.",
        ),
        Shipment.Status.IN_TRANSIT: (
            "Your order is on the way",
            f"Order #{order.pk} is moving through the delivery network.",
        ),
        Shipment.Status.OUT_FOR_DELIVERY: (
            "Your order is out for delivery",
            f"Order #{order.pk} is on the final delivery stage.",
        ),
        Shipment.Status.RETURNED: (
            "Your order is being returned",
            f"Order #{order.pk} has entered the return process. Contact Customer Care if you need assistance.",
        ),
        Shipment.Status.CANCELLED: (
            "Your shipment was cancelled",
            f"The shipment for order #{order.pk} has been cancelled. Contact Customer Care if this is unexpected.",
        ),
    }
    customer_update = customer_updates.get(new_status)
    if customer_update:
        from notifications.services import create_notification
        create_notification(
            order.user,
            customer_update[0],
            customer_update[1],
            notification_type="shipment",
            related_id=shipment.pk,
            related_type="shipment",
        )

    if new_status == Shipment.Status.DELIVERED:
        # Snapshot the assigned courier's earning before fleet assignment release.
        # This creates a Finance-review record only; it never sends money.
        from .courier_earnings import create_courier_earning_for_delivery
        create_courier_earning_for_delivery(shipment.pk, actor=actor)
        consume_order_reservations(order)
        from notifications.services import create_notification
        create_notification(
            order.user,
            "Your order was delivered",
            f"Order #{order.pk} has been marked delivered. Recipient: {recipient_name}.",
            notification_type="order", related_id=order.pk, related_type="order",
        )
        if order.payment_method == "cash_on_delivery":
            from commissions.models import CommissionEntry
            from commissions.services import record_order_commissions
            record_order_commissions(
                order=order,
                eligibility_event=CommissionEntry.EligibilityEvent.COD_DELIVERED,
                actor=actor,
            )

        # Release the fleet allocation only after the verified delivery transaction
        # has passed every proof, OTP and order-state check above.
        from .models import ShipmentAssignment, ShipmentAssignmentEvent
        active_assignments = list(
            ShipmentAssignment.objects.select_for_update().filter(
                shipment=shipment, active=True
            )
        )
        released_at = timezone.now()
        for assignment in active_assignments:
            assignment.active = False
            assignment.released_at = released_at
            assignment.save(update_fields=["active", "released_at"])
            ShipmentAssignmentEvent.objects.create(
                assignment=assignment,
                actor=actor,
                action="released",
                detail="Fleet resources released after verified delivery completion.",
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
    if order.payment_method != "cash_on_delivery":
        from payments.models import Payment
        verified_payment = Payment.objects.filter(
            order=order,
            user=order.user,
            provider=order.payment_method,
            status=Payment.Status.SUCCEEDED,
            amount=order.total,
            currency__iexact=order.currency,
        ).exists()
        if order.status != Order.Status.PAID or not verified_payment:
            raise ValueError(
                "Seller preparation for an online order requires a successful, amount- and currency-matched payment."
            )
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
