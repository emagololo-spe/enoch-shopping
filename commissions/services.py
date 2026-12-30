from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from orders.models import Order
from payments.models import Payment

from .models import Commission, CommissionEntry


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@transaction.atomic
def create_commission(
    *, seller, order_reference, order_amount, commission_rate,
    buyer=None, currency="UGX", notes=""
):
    """Legacy order-level commission helper retained for compatibility."""
    amount = Decimal(str(order_amount))
    rate = Decimal(str(commission_rate))
    if amount <= 0:
        raise ValueError("order_amount must be greater than zero")
    if rate < 0 or rate > 100:
        raise ValueError("commission_rate must be between 0 and 100")

    return Commission.objects.get_or_create(
        seller=seller,
        order_reference=str(order_reference),
        defaults={
            "buyer": buyer,
            "currency": currency,
            "order_amount": amount,
            "commission_rate": rate,
            "notes": notes,
        },
    )


@transaction.atomic
def record_order_commissions(*, order, eligibility_event, actor):
    """Create immutable per-item commission snapshots after a verified event.

    Online orders require a succeeded payment. COD orders require delivery
    confirmation. Only sellers with an approved agreement are eligible.
    Platform-owned products never create seller commission entries.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    if eligibility_event == CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED:
        payment = Payment.objects.filter(order=order, status=Payment.Status.SUCCEEDED).first()
        if not payment or order.payment_method == "cash_on_delivery":
            raise ValueError("A verified non-COD payment is required.")
        if order.status not in {
            Order.Status.PAID, Order.Status.PROCESSING,
            Order.Status.SHIPPED, Order.Status.DELIVERED,
        }:
            raise ValueError("Order has not reached a paid state.")
    elif eligibility_event == CommissionEntry.EligibilityEvent.COD_DELIVERED:
        if order.payment_method != "cash_on_delivery" or order.status != Order.Status.DELIVERED:
            raise ValueError("COD delivery must be confirmed before commission is recorded.")
    else:
        raise ValueError("Unsupported commission eligibility event.")

    created_entries = []
    items = order.items.select_related("product", "product__seller").order_by("pk")
    for item in items:
        seller = item.product.seller
        if seller is None:
            continue
        if (
            seller.status != seller.Status.VERIFIED
            or not seller.commission_agreement_approved
            or not seller.commission_agreement_reference.strip()
        ):
            continue

        gross = money(item.unit_price * item.quantity)
        rate = Decimal(str(seller.commission_rate))
        commission_amount = money(gross * rate / Decimal("100"))
        idempotency_key = f"order-item:{item.pk}:commission:v1"
        entry, created = CommissionEntry.objects.get_or_create(
            order_item=item,
            defaults={
                "seller": seller,
                "buyer": order.user,
                "order_reference": f"ORDER-{order.pk}",
                "currency": order.currency,
                "gross_amount": gross,
                "commission_rate": rate,
                "commission_amount": commission_amount,
                "seller_net_amount": money(gross - commission_amount),
                "eligibility_event": eligibility_event,
                "idempotency_key": idempotency_key,
            },
        )
        from group_finance.services import post_marketplace_commission_entry
        post_marketplace_commission_entry(entry, actor)
        if created:
            created_entries.append(entry)
    return created_entries


@transaction.atomic
def record_confirmed_refund(
    *, commission_entry_id, refunded_gross_amount, refund_reference,
    provider_reference, evidence_reference, reason, idempotency_key, processed_by,
    refund_request_id=None,
):
    """Record a confirmed external refund and its proportional seller-ledger reversal.

    This function records evidence only; it never initiates a customer refund.
    """
    from django.db.models import Sum
    from .models import RefundAdjustment

    entry = CommissionEntry.objects.select_for_update().get(pk=commission_entry_id)
    refund_request = None
    if refund_request_id is not None:
        from orders.models import RefundRequest
        refund_request = RefundRequest.objects.select_for_update().select_related("order_item").get(pk=refund_request_id)
        if refund_request.order_item_id != entry.order_item_id:
            raise ValueError("Refund request does not match the commission entry order item.")
    key = str(idempotency_key or "").strip()
    if not key or len(key) > 100:
        raise ValueError("A valid idempotency key is required.")
    existing = RefundAdjustment.objects.filter(idempotency_key=key).first()
    if existing:
        if existing.commission_entry_id != entry.pk:
            raise ValueError("Idempotency key belongs to another commission entry.")
        if refund_request is not None and existing.refund_request_id != refund_request.pk:
            raise ValueError("Idempotency key is already linked to another refund request.")
        requested = money(refunded_gross_amount)
        if (
            existing.refunded_gross_amount != requested
            or existing.refund_reference != str(refund_reference).strip()
            or existing.provider_reference != str(provider_reference).strip()
            or existing.evidence_reference != str(evidence_reference).strip()
        ):
            raise ValueError("Idempotency key was reused with different refund details.")
        return existing, False

    if refund_request is not None and refund_request.status != RefundRequest.Status.APPROVED:
        raise ValueError("Only an approved customer refund request can be settled through this workflow.")
    if refund_request is not None and refund_request.reviewed_by_id is None:
        raise ValueError("The customer refund must have a recorded Finance approver before provider confirmation.")
    if refund_request is not None and refund_request.reviewed_by_id == processed_by.pk:
        raise ValueError("The person who approved the customer refund cannot record its provider confirmation.")
    if refund_request is not None and refund_request.return_request_id is not None:
        from shipping.models import ReturnRequest
        linked_return = ReturnRequest.objects.select_for_update().get(pk=refund_request.return_request_id)
        if linked_return.status != ReturnRequest.Status.RECEIVED:
            raise ValueError("A linked return must remain received and inspected before refund settlement.")

    provider_reference_value = str(provider_reference or "").strip()
    if provider_reference_value and RefundAdjustment.objects.filter(provider_reference=provider_reference_value).exists():
        raise ValueError("This provider refund reference has already been recorded.")

    try:
        gross_refund = money(refunded_gross_amount)
    except Exception as exc:
        raise ValueError("Refund amount must be a valid monetary amount.") from exc
    if gross_refund <= 0:
        raise ValueError("Refund amount must be greater than zero.")
    if refund_request is not None and gross_refund != refund_request.requested_amount:
        raise ValueError("Confirmed refund amount must exactly match the approved request amount.")
    refund_reference = str(refund_reference or "").strip()
    provider_reference = provider_reference_value
    evidence_reference = str(evidence_reference or "").strip()
    reason = str(reason or "").strip()
    if not all((refund_reference, provider_reference, evidence_reference, reason)):
        raise ValueError("Refund reference, provider reference, evidence and reason are required.")

    prior = RefundAdjustment.objects.filter(
        commission_entry=entry
    ).aggregate(total=Sum("refunded_gross_amount"))["total"] or Decimal("0.00")
    if prior + gross_refund > entry.gross_amount:
        raise ValueError("Cumulative refunds cannot exceed the original order-item gross amount.")

    commission_reversal = money(gross_refund * entry.commission_rate / Decimal("100"))
    seller_reversal = money(gross_refund - commission_reversal)
    adjustment = RefundAdjustment.objects.create(
        commission_entry=entry,
        refund_request=refund_request,
        refund_reference=refund_reference,
        provider_reference=provider_reference,
        evidence_reference=evidence_reference,
        reason=reason,
        currency=entry.currency,
        refunded_gross_amount=gross_refund,
        commission_reversal_amount=commission_reversal,
        seller_net_reversal_amount=seller_reversal,
        idempotency_key=key,
        processed_by=processed_by,
    )
    from group_finance.services import post_marketplace_refund_adjustment
    post_marketplace_refund_adjustment(adjustment, processed_by)
    if refund_request is not None:
        from orders.models import RefundRequestEvent
        refund_request.status = RefundRequest.Status.REFUNDED
        refund_request.save(update_fields=["status", "updated_at"])
        RefundRequestEvent.objects.create(
            refund_request=refund_request,
            from_status=RefundRequest.Status.APPROVED,
            to_status=RefundRequest.Status.REFUNDED,
            action="finance_provider_refund_confirmed",
            actor=processed_by,
            note="Provider-confirmed refund evidence recorded and commission reversal reconciled.",
        )
        from notifications.services import create_notification
        create_notification(
            refund_request.customer,
            "Your refund has been confirmed",
            f"Your refund for order item #{refund_request.order_item_id} has been confirmed and recorded.",
            notification_type="order",
            related_id=refund_request.pk,
            related_type="refund_request",
        )
    return adjustment, True
