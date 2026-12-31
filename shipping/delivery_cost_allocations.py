"""Transactional Finance workflow for delivery-fee/courier-cost allocations."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from payments.models import Payment
from group_finance.models import JournalEntry
from shipping.models import (
    CourierEarning,
    DeliveryCostAllocation,
    DeliveryCostAllocationEvent,
    OrderDeliveryLeg,
    Shipment,
)


def _posted_journal(reference, currency, expected_amount, side):
    journal = JournalEntry.objects.select_for_update().filter(reference=reference).first()
    if journal is None or journal.status != JournalEntry.Status.POSTED or journal.currency != currency:
        raise ValidationError("Required source journal is missing, unposted or in another currency.")
    lines = list(journal.lines.all())
    debits = sum((line.debit for line in lines), Decimal("0.00"))
    credits = sum((line.credit for line in lines), Decimal("0.00"))
    if debits != credits or (debits if side == "debit" else credits) != expected_amount:
        raise ValidationError("Source journal does not reconcile to the expected amount.")
    return journal


def _reserved_total(queryset):
    return queryset.filter(
        status__in=[DeliveryCostAllocation.Status.PENDING, DeliveryCostAllocation.Status.APPROVED]
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")


@transaction.atomic
def create_delivery_cost_allocation(*, delivery_leg_id, courier_earning_id, amount, actor):
    """Create a pending allocation; pending amounts reserve both source balances."""
    try:
        amount = Decimal(str(amount))
    except Exception as exc:
        raise ValidationError("Allocation amount must be a valid decimal.") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValidationError("Allocation amount must be greater than zero.")

    leg = OrderDeliveryLeg.objects.select_for_update().select_related("order").get(pk=delivery_leg_id)
    earning = CourierEarning.objects.select_for_update().select_related("shipment").get(pk=courier_earning_id)
    if earning.status not in (CourierEarning.Status.APPROVED, CourierEarning.Status.PAID):
        raise ValidationError("Courier earning must already be approved or paid.")
    if earning.shipment.order_id != leg.order_id:
        raise ValidationError("Courier shipment and seller delivery leg must belong to the same order.")
    if earning.shipment.status != Shipment.Status.DELIVERED or not earning.delivery_proof_id:
        raise ValidationError("Courier earning requires a delivered shipment and recorded delivery proof.")
    if DeliveryCostAllocation.objects.filter(delivery_leg=leg, courier_earning=earning).exists():
        raise ValidationError("This delivery-leg and courier-earning pair already has an allocation record.")
    if not leg.currency or leg.currency != earning.currency:
        raise ValidationError("Delivery leg and courier earning currencies must match.")
    if not Payment.objects.filter(order_id=leg.order_id, status=Payment.Status.SUCCEEDED).exists():
        raise ValidationError("Customer order payment is not confirmed.")
    order_delivery_total = sum(
        OrderDeliveryLeg.objects.filter(order_id=leg.order_id).values_list("fee", flat=True),
        Decimal("0.00"),
    )
    if order_delivery_total != leg.order.shipping_fee:
        raise ValidationError("Seller delivery legs do not reconcile to the order shipping total.")
    _posted_journal(
        f"AUTO-DELIVERY-FEE-ORDER-{leg.order_id}",
        leg.order.currency,
        leg.order.shipping_fee,
        "credit",
    )
    _posted_journal(
        f"AUTO-COURIER-EARNING-{earning.pk}-ACCRUAL",
        earning.currency,
        earning.amount,
        "credit",
    )
    leg_reserved = _reserved_total(DeliveryCostAllocation.objects.filter(delivery_leg=leg))
    earning_reserved = _reserved_total(DeliveryCostAllocation.objects.filter(courier_earning=earning))
    if leg_reserved + amount > leg.fee:
        raise ValidationError("Allocation exceeds the remaining delivery-fee leg amount.")
    if earning_reserved + amount > earning.amount:
        raise ValidationError("Allocation exceeds the remaining courier earning amount.")
    allocation = DeliveryCostAllocation.objects.create(
        delivery_leg=leg,
        courier_earning=earning,
        currency=leg.currency,
        amount=amount,
        created_by=actor,
    )
    DeliveryCostAllocationEvent.objects.create(
        allocation=allocation, action="created", actor=actor,
        detail="Pending allocation created; amount reserved pending independent Finance review.",
    )
    return allocation


@transaction.atomic
def decide_delivery_cost_allocation(*, allocation_id, actor, decision, note=""):
    if decision not in ("approve", "reject"):
        raise ValidationError("Decision must be approve or reject.")
    allocation = DeliveryCostAllocation.objects.select_for_update().get(pk=allocation_id)
    if allocation.status != DeliveryCostAllocation.Status.PENDING:
        raise ValidationError("Only pending allocations can be decided.")
    if allocation.created_by_id == actor.pk:
        raise ValidationError("Allocation creator cannot review their own allocation.")
    if not note or not note.strip():
        raise ValidationError("A review note is required.")
    leg = OrderDeliveryLeg.objects.select_for_update().select_related("order").get(pk=allocation.delivery_leg_id)
    earning = CourierEarning.objects.select_for_update().select_related("shipment").get(pk=allocation.courier_earning_id)
    if decision == "approve":
        if earning.status not in (CourierEarning.Status.APPROVED, CourierEarning.Status.PAID):
            raise ValidationError("Courier earning is no longer eligible for allocation.")
        if earning.shipment.order_id != leg.order_id or leg.currency != earning.currency:
            raise ValidationError("Source relationship or currency no longer matches.")
        if earning.shipment.status != Shipment.Status.DELIVERED or not earning.delivery_proof_id:
            raise ValidationError("Courier delivery proof or delivered status is no longer valid.")
        if not Payment.objects.filter(order_id=leg.order_id, status=Payment.Status.SUCCEEDED).exists():
            raise ValidationError("Customer order payment is no longer confirmed.")
        order_delivery_total = sum(
            OrderDeliveryLeg.objects.filter(order_id=leg.order_id).values_list("fee", flat=True),
            Decimal("0.00"),
        )
        if order_delivery_total != leg.order.shipping_fee:
            raise ValidationError("Seller delivery legs no longer reconcile to the order shipping total.")
        _posted_journal(
            f"AUTO-DELIVERY-FEE-ORDER-{leg.order_id}",
            leg.order.currency, leg.order.shipping_fee, "credit",
        )
        _posted_journal(
            f"AUTO-COURIER-EARNING-{earning.pk}-ACCRUAL",
            earning.currency, earning.amount, "credit",
        )
        status_value = DeliveryCostAllocation.Status.APPROVED
        action = "approved"
    else:
        status_value = DeliveryCostAllocation.Status.REJECTED
        action = "rejected"
    allocation.status = status_value
    allocation.reviewed_by = actor
    allocation.reviewed_at = timezone.now()
    allocation.review_note = note.strip()[:500]
    allocation.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note"])
    DeliveryCostAllocationEvent.objects.create(
        allocation=allocation, action=action, actor=actor, detail=allocation.review_note,
    )
    return allocation
