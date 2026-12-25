from decimal import Decimal

from django.db.models import Sum

from commissions.models import CommissionEntry, RefundAdjustment
from sellers.models import SellerPayout


ZERO = Decimal("0.00")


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
            "approved_seller_earnings": str(earned),
            "refund_reversals": str(reversals),
            "pending_payouts": str(pending),
            "processing_payouts": str(processing),
            "settled_payouts": str(paid),
            "unpaid_seller_liability": str(liability),
            "available_balance": str(max(liability - pending - processing, ZERO)),
        })
    return balances
