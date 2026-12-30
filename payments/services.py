"""Shared, idempotent side effects for independently verified order payments."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from .models import Payment, PaymentEvent


@transaction.atomic
def confirm_verified_order_payment(*, payment, order, actor, provider_result):
    """Confirm a previously verified payment and run the central order effects.

    Callers must independently authenticate the provider/deposit evidence and
    lock both payment and order. This function is not an API and accepts no
    client-supplied confirmation claims.
    """
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    from orders.models import Order
    order = Order.objects.select_for_update().get(pk=order.pk)

    if payment.status == Payment.Status.SUCCEEDED:
        if payment.provider == "cash_on_delivery":
            from payments.models import CODReconciliation
            from shipping.models import DeliveryProof, Shipment
            shipment = Shipment.objects.filter(order=order, status=Shipment.Status.DELIVERED).first()
            if not (
                order.payment_method == "cash_on_delivery"
                and order.status == Order.Status.DELIVERED
                and payment.user_id == order.user_id
                and payment.amount == order.total
                and payment.currency.upper() == order.currency.upper()
                and shipment
                and DeliveryProof.objects.filter(shipment=shipment).exists()
                and CODReconciliation.objects.filter(
                    payment=payment, status=CODReconciliation.Status.APPROVED,
                ).exists()
            ):
                raise DjangoValidationError("A COD payment without a matching delivered order and approved reconciliation cannot be treated as confirmed.")
        return payment
    if payment.status != Payment.Status.PENDING:
        raise DjangoValidationError("Only a pending payment can be confirmed.")
    if not (
        payment.order_id == order.pk
        and payment.user_id == order.user_id
        and payment.provider == order.payment_method
        and payment.amount == order.total
        and payment.currency.upper() == order.currency.upper()
    ):
        raise DjangoValidationError("Payment does not exactly match the order.")
    if order.payment_method == "cash_on_delivery":
        from payments.models import CODReconciliation
        from shipping.models import DeliveryProof, Shipment
        shipment = Shipment.objects.filter(order=order, status=Shipment.Status.DELIVERED).first()
        approved_reconciliation = CODReconciliation.objects.filter(
            payment=payment, status=CODReconciliation.Status.APPROVED, approved_by=actor,
        ).exists()
        if not (
            order.status == Order.Status.DELIVERED
            and shipment
            and DeliveryProof.objects.filter(shipment=shipment).exists()
            and payment.provider == "cash_on_delivery"
            and approved_reconciliation
        ):
            raise DjangoValidationError("COD confirmation requires delivered proof and an independently approved reconciliation linked to this payment.")
    elif order.status not in {Order.Status.PENDING, Order.Status.PAID}:
        raise DjangoValidationError("The order is no longer payable through this confirmation path.")

    payment.status = Payment.Status.SUCCEEDED
    # Retain only an allowlisted status label; never persist raw provider
    # payloads, credentials, payer details or response objects here.
    safe_status = (
        str(provider_result.get("provider_status", "verified"))[:40]
        if isinstance(provider_result, dict) else "verified"
    )
    payment.metadata = {
        "external_id": (payment.metadata or {}).get("external_id", ""),
        "verified_provider_status": {"status": safe_status},
    }
    payment.save(update_fields=["status", "metadata", "updated_at"])
    PaymentEvent.objects.create(
        payment=payment,
        event_type=PaymentEvent.EventType.SUCCEEDED,
        previous_status=Payment.Status.PENDING,
        current_status=payment.status,
        provider_reference=payment.reference,
        note="Payment evidence was independently verified and matched.",
        safe_metadata={"verification_result": "matched"},
    )
    if order.status == Order.Status.PENDING:
        order.status = Order.Status.PAID
        order.save(update_fields=["status", "updated_at"])

    from orders.stock import consume_order_reservations
    consume_order_reservations(order)
    from commissions.services import record_order_commissions
    record_order_commissions(
        order=order,
        eligibility_event="cod_delivered" if order.payment_method == "cash_on_delivery" else "payment_confirmed",
        actor=actor,
    )

    if order.delivery_legs.exists():
        from group_finance.services import post_marketplace_delivery_fee_entry
        from group_finance.models import FinanceAuditEvent
        try:
            post_marketplace_delivery_fee_entry(order, actor)
        except DjangoValidationError as exc:
            FinanceAuditEvent.objects.create(
                entity_type="order",
                object_id=order.pk,
                action="delivery_fee_posting_pending",
                actor=actor,
                note="Payment was confirmed; delivery-fee ledger recognition requires Finance configuration or review.",
                metadata={
                    "order_reference": str(order.pk),
                    "currency": order.currency,
                    "delivery_fee": str(order.shipping_fee),
                    "reason": str(exc)[:500],
                },
            )

    from notifications.services import create_notification
    seller_profiles = (
        order.items.filter(product__seller__isnull=False)
        .values_list("product__seller_id", flat=True).distinct()
    )
    from sellers.models import SellerProfile
    for seller in SellerProfile.objects.filter(
        pk__in=seller_profiles
    ).select_related("user"):
        item_names = list(
            order.items.filter(product__seller=seller)
            .values_list("product_name", flat=True).distinct()
        )
        if order.status == Order.Status.DELIVERED and order.payment_method == "cash_on_delivery":
            notification_title = "Cash-on-delivery payment reconciled"
            notification_message = f"Cash for delivered order #{order.pk} has been reconciled to ETG central account."
        else:
            notification_title = "Payment confirmed — prepare your order"
            notification_message = f"Payment for order #{order.pk} is verified. You may begin preparation for: {', '.join(item_names[:5])}."
        create_notification(
            seller.user, notification_title, notification_message,
            notification_type="order", related_id=order.pk, related_type="order",
        )
    return payment
