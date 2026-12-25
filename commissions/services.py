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
def record_order_commissions(*, order, eligibility_event):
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
        if (\n            seller.status != seller.Status.VERIFIED\n            or not seller.commission_agreement_approved\n            or not seller.commission_agreement_reference.strip()\n        ):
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
        if created:
            created_entries.append(entry)
    return created_entries
