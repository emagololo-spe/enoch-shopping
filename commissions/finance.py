from decimal import Decimal

from django.db.models import Sum

from commissions.models import CommissionEntry, RefundAdjustment
from sellers.models import SellerPayout


ZERO = Decimal("0.00")


def money_string(value):
    return format(Decimal(value or ZERO).quantize(Decimal("0.01")), "f")


def seller_wallet_balances(seller):
    entries = CommissionEntry.objects.filter(
        seller=seller, status=CommissionEntry.Status.APPROVED
    )
    adjustments = RefundAdjustment.objects.filter(
        commission_entry__seller=seller,
        commission_entry__status=CommissionEntry.Status.APPROVED,
    )
    payouts = SellerPayout.objects.filter(seller=seller)
    currencies = set(entries.values_list("currency", flat=True))
    currencies.update(adjustments.values_list("currency", flat=True))
    currencies.update(payouts.values_list("currency", flat=True))

    balances = []
    for currency in sorted(currencies):
        earned = entries.filter(currency=currency).aggregate(
            total=Sum("seller_net_amount")
        )["total"] or ZERO
        reversals = adjustments.filter(currency=currency).aggregate(
            total=Sum("seller_net_reversal_amount")
        )["total"] or ZERO
        payout_totals = {
            row["status"]: row["total"] or ZERO
            for row in payouts.filter(currency=currency).values("status").annotate(total=Sum("amount"))
        }
        pending = payout_totals.get(SellerPayout.Status.PENDING, ZERO)
        processing = payout_totals.get(SellerPayout.Status.PROCESSING, ZERO)
        paid = payout_totals.get(SellerPayout.Status.PAID, ZERO)
        liability = earned - reversals - paid
        balances.append({
            "currency": currency,
            "approved_seller_earnings": money_string(earned),
            "refund_reversals": money_string(reversals),
            "pending_payouts": money_string(pending),
            "processing_payouts": money_string(processing),
            "settled_payouts": money_string(paid),
            "unpaid_seller_liability": money_string(liability),
            "available_balance": money_string(max(liability - pending - processing, ZERO)),
        })
    return balances
