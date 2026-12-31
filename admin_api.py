from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Count, Sum
from rest_framework import permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from catalog.models import Product
from orders.models import Order
from sellers.models import SellerProfile, SellerPayout
from commissions.models import CommissionEntry, RefundAdjustment
from commissions.finance import money_string


ZERO = Decimal("0.00")
REVENUE_ORDER_STATUSES = [
    Order.Status.PAID, Order.Status.PROCESSING,
    Order.Status.SHIPPED, Order.Status.DELIVERED,
]


@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def dashboard(request):
    User = get_user_model()
    return Response({
        "users": User.objects.count(),
        "sellers": SellerProfile.objects.count(),
        "products": Product.objects.count(),
        "orders": Order.objects.count(),
        "order_value": str(Order.objects.aggregate(total=Sum("total"))["total"] or 0),
        "orders_by_status": list(Order.objects.values("status").annotate(count=Count("id")).order_by("status")),
    })


@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def finance_dashboard(request):
    """Read-only management view; values are ledger summaries, not audited profit."""
    currencies = set(
        Order.objects.filter(status__in=REVENUE_ORDER_STATUSES).values_list("currency", flat=True)
    )
    currencies.update(CommissionEntry.objects.values_list("currency", flat=True))
    currencies.update(RefundAdjustment.objects.values_list("currency", flat=True))
    currencies.update(SellerPayout.objects.values_list("currency", flat=True))

    rows = []
    for currency in sorted(currencies):
        orders = Order.objects.filter(
            currency=currency, status__in=REVENUE_ORDER_STATUSES
        )
        entries = CommissionEntry.objects.filter(
            currency=currency, status=CommissionEntry.Status.APPROVED
        )
        refunds = RefundAdjustment.objects.filter(
            currency=currency,
            commission_entry__status=CommissionEntry.Status.APPROVED,
        )
        payouts = SellerPayout.objects.filter(currency=currency)
        sales = orders.aggregate(total=Sum("total"))["total"] or ZERO
        commission = entries.aggregate(total=Sum("commission_amount"))["total"] or ZERO
        seller_earnings = entries.aggregate(total=Sum("seller_net_amount"))["total"] or ZERO
        commission_reversal = refunds.aggregate(total=Sum("commission_reversal_amount"))["total"] or ZERO
        seller_reversal = refunds.aggregate(total=Sum("seller_net_reversal_amount"))["total"] or ZERO
        paid = payouts.filter(status=SellerPayout.Status.PAID).aggregate(total=Sum("amount"))["total"] or ZERO
        pending = payouts.filter(status=SellerPayout.Status.PENDING).aggregate(total=Sum("amount"))["total"] or ZERO
        processing = payouts.filter(status=SellerPayout.Status.PROCESSING).aggregate(total=Sum("amount"))["total"] or ZERO
        liability = seller_earnings - seller_reversal - paid
        rows.append({
            "currency": currency,
            "paid_order_count": orders.count(),
            "gross_sales": money_string(sales),
            "approved_platform_commission": money_string(commission),
            "commission_refund_reversals": money_string(commission_reversal),
            "net_platform_commission": money_string(commission - commission_reversal),
            "approved_seller_earnings": money_string(seller_earnings),
            "seller_refund_reversals": money_string(seller_reversal),
            "settled_seller_payouts": money_string(paid),
            "pending_seller_payouts": money_string(pending),
            "processing_seller_payouts": money_string(processing),
            "unpaid_seller_liability": money_string(liability),
            "available_seller_balance": money_string(max(liability - pending - processing, ZERO)),
        })
    return Response({
        "accounting_basis": "Approved order-item commission ledger and provider-confirmed refund adjustments",
        "currency_balances": rows,
        "limitations": [
            "This is an operational ledger summary, not audited profit or a statutory financial statement.",
            "Operating expenses, taxes, payment-provider fees, legacy order-level commissions and unrecorded refunds are excluded.",
            "Provider payouts and refunds are not initiated by this dashboard.",
        ],
    })
