"""Controlled COD cash declaration and Finance reconciliation services."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from orders.models import Order
from shipping.models import CourierEarning, DeliveryProof, Shipment
from .models import (
    CODCashDeclaration, CODDeposit, CODReconciliation, CODReconciliationEvent,
    CODDepositAllocation, CODDepositAllocationEvent, Payment,
)


def _approved_destination_codes():
    value = getattr(settings, "ETG_COD_APPROVED_DESTINATION_CODES", ())
    return {str(code).strip() for code in value if str(code).strip()}


@transaction.atomic
def submit_cod_cash_declaration(*, shipment_id, courier, amount, currency, collected_at, evidence_reference):
    shipment = Shipment.objects.select_for_update().select_related("order").get(pk=shipment_id)
    order = Order.objects.select_for_update().get(pk=shipment.order_id)
    if order.payment_method != "cash_on_delivery":
        raise ValidationError("Only cash-on-delivery orders accept a cash declaration.")
    if shipment.status != Shipment.Status.DELIVERED or not DeliveryProof.objects.filter(shipment=shipment).exists():
        raise ValidationError("A delivered shipment with recorded delivery proof is required.")
    earning = CourierEarning.objects.select_for_update().filter(
        shipment=shipment, courier_user=courier, status=CourierEarning.Status.ON_HOLD
    ).first()
    if earning is None:
        raise ValidationError("Only the courier assigned to this delivered shipment may declare its cash.")
    if Payment.objects.filter(order=order, status=Payment.Status.SUCCEEDED).exists():
        raise ValidationError("This order already has a confirmed payment.")
    if CODCashDeclaration.objects.filter(order=order).exists():
        raise ValidationError("A cash declaration has already been submitted for this order; contact Finance if it needs correction.")
    amount = Decimal(str(amount))
    currency = str(currency or "").strip().upper()
    evidence_reference = str(evidence_reference or "").strip()
    if amount <= 0 or currency != order.currency.upper() or not evidence_reference:
        raise ValidationError("A positive amount, the order currency and an evidence reference are required.")
    if collected_at > timezone.now() or collected_at < shipment.created_at:
        raise ValidationError("Cash collection time must be within the shipment's delivery period and cannot be in the future.")
    declaration = CODCashDeclaration.objects.create(
        order=order, shipment=shipment, courier=courier, declared_amount=amount,
        currency=currency, expected_order_total=order.total,
        expected_currency=order.currency.upper(), collected_at=collected_at,
        evidence_reference=evidence_reference[:240],
    )
    from group_finance.models import FinanceAuditEvent
    FinanceAuditEvent.objects.create(
        entity_type="cod_cash_declaration", object_id=declaration.pk,
        action="submitted", actor=courier,
        note="Courier cash declaration recorded; this is not payment confirmation.",
        metadata={"order_id": order.pk, "shipment_id": shipment.pk,
                  "amount": str(amount), "currency": currency},
    )
    return declaration


@transaction.atomic
def record_cod_central_deposit(*, actor, provider, provider_reference, destination_code, amount, currency, deposited_at, statement_evidence_reference):
    provider = str(provider or "").strip().lower()
    provider_reference = str(provider_reference or "").strip()
    destination_code = str(destination_code or "").strip()
    currency = str(currency or "").strip().upper()
    statement_evidence_reference = str(statement_evidence_reference or "").strip()
    amount = Decimal(str(amount))
    if not _approved_destination_codes() or destination_code not in _approved_destination_codes():
        raise ValidationError("The destination is not configured as an approved ETG COD collection account.")
    if not all((provider, provider_reference, statement_evidence_reference, currency)) or amount <= 0:
        raise ValidationError("Provider, unique deposit reference, positive amount, currency and statement evidence are required.")
    if deposited_at > timezone.now():
        raise ValidationError("A central deposit cannot have a future timestamp.")
    deposit = CODDeposit.objects.create(
        provider=provider[:40], provider_reference=provider_reference[:160],
        destination_code=destination_code[:64], amount=amount, currency=currency,
        deposited_at=deposited_at, statement_evidence_reference=statement_evidence_reference[:240],
        recorded_by=actor,
    )
    from group_finance.models import FinanceAuditEvent
    FinanceAuditEvent.objects.create(
        entity_type="cod_deposit", object_id=deposit.pk, action="recorded", actor=actor,
        note="Central COD deposit evidence recorded for independent reconciliation.",
        metadata={"provider": deposit.provider, "provider_reference": deposit.provider_reference,
                  "destination_code": deposit.destination_code, "amount": str(deposit.amount),
                  "currency": deposit.currency},
    )
    return deposit


@transaction.atomic
def create_cod_reconciliation(*, actor, declaration_id, deposit_id, amount=None):
    declaration = CODCashDeclaration.objects.select_for_update().select_related(
        "order", "shipment", "courier"
    ).get(pk=declaration_id)
    deposit = CODDeposit.objects.select_for_update().get(pk=deposit_id)
    if deposit.status != CODDeposit.Status.RECORDED:
        raise ValidationError("Only an available, unreversed central deposit can be allocated.")
    order = Order.objects.select_for_update().get(pk=declaration.order_id)
    proof = DeliveryProof.objects.filter(shipment=declaration.shipment).first()
    if declaration.shipment.order_id != order.pk or order.payment_method != "cash_on_delivery":
        raise ValidationError("The declaration is not linked to this COD order and shipment.")
    if declaration.shipment.status != Shipment.Status.DELIVERED or proof is None:
        raise ValidationError("A delivered shipment and delivery proof are required.")
    if declaration.declared_amount != declaration.expected_order_total or declaration.currency.upper() != declaration.expected_currency.upper():
        raise ValidationError("Partial or mismatched courier declarations remain in exception review.")
    if order.total != declaration.expected_order_total or order.currency.upper() != declaration.expected_currency.upper():
        raise ValidationError("The order total changed after the courier declaration; manual exception review is required.")
    if deposit.currency.upper() != declaration.currency.upper():
        raise ValidationError("Deposit and declaration currencies must match; FX is not supported.")
    allocation_amount = Decimal(str(amount if amount is not None else declaration.expected_order_total))
    if allocation_amount <= 0:
        raise ValidationError("Allocation amount must be positive.")
    already_reserved = CODDepositAllocation.objects.filter(
        deposit=deposit,
        status__in=[CODDepositAllocation.Status.PENDING, CODDepositAllocation.Status.APPROVED],
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if already_reserved + allocation_amount > deposit.amount:
        raise ValidationError("This allocation exceeds the deposit's remaining available balance.")
    if deposit.deposited_at < declaration.collected_at:
        raise ValidationError("The central deposit cannot predate the courier's cash collection.")
    if actor.pk in {declaration.courier_id, proof.recorded_by_id, deposit.recorded_by_id}:
        raise ValidationError("The courier, delivery actor and deposit recorder cannot create the reconciliation request.")
    if Payment.objects.filter(order=order).exists():
        raise ValidationError("A payment record already exists for this order; reconcile it before proceeding.")
    if allocation_amount > declaration.expected_order_total:
        raise ValidationError("Allocations cannot exceed the COD order total.")
    item = CODReconciliation.objects.create(
        declaration=declaration, deposit=deposit, matched_amount=allocation_amount,
        currency=deposit.currency.upper(), recorded_by=actor,
    )
    allocation = CODDepositAllocation.objects.create(
        reconciliation=item, deposit=deposit, amount=allocation_amount,
        currency=deposit.currency.upper(), created_by=actor,
        provider_reference_snapshot=deposit.provider_reference,
        statement_evidence_snapshot=deposit.statement_evidence_reference,
    )
    CODDepositAllocationEvent.objects.create(
        allocation=allocation, action="created", actor=actor,
        note="Deposit funds reserved pending independent Finance approval.",
    )
    CODReconciliationEvent.objects.create(
        reconciliation=item, action="submitted", actor=actor,
        note="COD deposit allocation submitted for independent approval.",
        metadata={"currency": item.currency, "amount": str(allocation_amount)},
    )
    return item


@transaction.atomic
def approve_cod_reconciliation(*, reconciliation_id, actor, note=""):
    item = CODReconciliation.objects.select_for_update().select_related(
        "declaration__order", "declaration__shipment", "declaration__courier",
        "deposit", "recorded_by"
    ).get(pk=reconciliation_id)
    if item.status != CODReconciliation.Status.PENDING:
        raise ValidationError("Only pending COD reconciliations can be approved.")
    declaration = item.declaration
    deposit = item.deposit
    allocations = list(item.allocations.select_related("deposit", "created_by").order_by("pk"))
    if not allocations:
        raise ValidationError("At least one deposit allocation is required.")
    order = Order.objects.select_for_update().get(pk=declaration.order_id)
    proof = DeliveryProof.objects.filter(shipment=declaration.shipment).first()
    if (
        proof is None
        or declaration.shipment.status != Shipment.Status.DELIVERED
        or declaration.shipment.order_id != order.pk
        or order.payment_method != "cash_on_delivery"
    ):
        raise ValidationError("The COD order, delivered shipment and delivery proof must still match.")
    for allocation in allocations:
        if (
            allocation.amount <= 0
            or allocation.currency.upper() != order.currency.upper()
            or allocation.deposit.currency.upper() != order.currency.upper()
        ):
            raise ValidationError("Every approved allocation and deposit must match the COD order currency and have a positive amount.")
        if allocation.deposit.deposited_at < declaration.collected_at:
            raise ValidationError("An allocated central deposit cannot predate cash collection.")
        if allocation.status != CODDepositAllocation.Status.APPROVED:
            raise ValidationError("Every allocation must be independently approved before payment confirmation.")
        if allocation.deposit.status != CODDeposit.Status.RECORDED:
            raise ValidationError("An allocated deposit is reversed or unavailable.")
        if allocation.deposit.destination_code not in _approved_destination_codes():
            raise ValidationError("An allocated deposit destination is not currently approved.")
        if allocation.provider_reference_snapshot != allocation.deposit.provider_reference or allocation.statement_evidence_snapshot != allocation.deposit.statement_evidence_reference:
            raise ValidationError("Allocated deposit evidence no longer matches its immutable snapshot.")
    approved_total = item.allocations.filter(
        status=CODDepositAllocation.Status.APPROVED
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if approved_total != declaration.expected_order_total:
        raise ValidationError("The order must be fully funded by independently approved allocations before payment confirmation.")
    earning = CourierEarning.objects.select_for_update().filter(
        shipment=declaration.shipment,
        courier_user=declaration.courier,
        status=CourierEarning.Status.ON_HOLD,
    ).first()
    if earning is None:
        raise ValidationError("The declaring courier must still have the held earning for this delivered shipment.")
    prohibited_actors = {
        item.recorded_by_id, declaration.courier_id, proof.recorded_by_id,
        *(allocation.created_by_id for allocation in allocations),
        *(allocation.deposit.recorded_by_id for allocation in allocations),
        *(allocation.approved_by_id for allocation in allocations),
    }
    if actor.pk in prohibited_actors:
        raise ValidationError("The requester, allocation creators, deposit recorders, courier and delivery actor cannot approve.")
    if not (
        declaration.declared_amount == declaration.expected_order_total == order.total
        and declaration.currency.upper() == declaration.expected_currency.upper() == order.currency.upper()
    ):
        raise ValidationError("The order and courier declaration do not match exactly.")
    if Payment.objects.filter(order=order).exists():
        raise ValidationError("A payment record already exists for this order.")
    payment = Payment.objects.create(
        order=order, user=order.user, provider="cash_on_delivery",
        reference=f"COD-RECON-{item.pk}", amount=order.total,
        currency=order.currency.upper(), status=Payment.Status.PENDING,
        metadata={"cod_reconciliation_id": item.pk},
    )
    now = timezone.now()
    # Link the pending payment to the approved reconciliation inside this same
    # transaction before calling the shared service. If confirmation fails,
    # the entire approval and payment creation roll back together.
    updated = CODReconciliation.objects.filter(
        pk=item.pk, status=CODReconciliation.Status.PENDING
    ).update(
        status=CODReconciliation.Status.APPROVED, approved_by=actor,
        approved_at=now, decision_note=str(note or "").strip()[:500], payment=payment,
    )
    if updated != 1:
        raise ValidationError("This COD reconciliation has already been reviewed; refresh the register.")
    from .services import confirm_verified_order_payment
    payment = confirm_verified_order_payment(
        payment=payment, order=order, actor=actor,
        provider_result={"provider_status": "COD_RECONCILED"},
    )
    CODReconciliationEvent.objects.create(
        reconciliation=item, action="approved", actor=actor,
        note=str(note or "Independent central deposit evidence reconciled.")[:500],
        metadata={"payment_id": payment.pk, "payment_reference": payment.reference},
    )
    from group_finance.models import FinanceAuditEvent
    FinanceAuditEvent.objects.create(
        entity_type="cod_reconciliation", object_id=item.pk, action="approved",
        actor=actor, note=str(note or "COD central deposit reconciled.")[:500],
        metadata={"order_id": order.pk, "deposit_id": deposit.pk, "payment_id": payment.pk,
                  "amount": str(payment.amount), "currency": payment.currency},
    )
    item.status = CODReconciliation.Status.APPROVED
    item.approved_by = actor
    item.approved_at = now
    item.payment = payment
    return item


@transaction.atomic
def reject_cod_reconciliation(*, reconciliation_id, actor, note):
    item = CODReconciliation.objects.select_for_update().select_related(
        "declaration__courier", "declaration__shipment", "deposit", "recorded_by"
    ).get(pk=reconciliation_id)
    note = str(note or "").strip()
    if item.status != CODReconciliation.Status.PENDING:
        raise ValidationError("Only pending COD reconciliations can be rejected.")
    if item.allocations.filter(status=CODDepositAllocation.Status.APPROVED).exists():
        raise ValidationError("A reconciliation with approved deposit allocations cannot be rejected through this endpoint; approved funds require a formal reversal/refund workflow.")
    proof = DeliveryProof.objects.filter(shipment=item.declaration.shipment).first()
    if not note:
        raise ValidationError("A reason is required when rejecting a reconciliation.")
    blocked_actors = {
        item.recorded_by_id, item.declaration.courier_id,
        getattr(proof, "recorded_by_id", None),
        *(item.allocations.values_list("created_by_id", flat=True)),
        *(item.allocations.values_list("deposit__recorded_by_id", flat=True)),
    }
    if actor.pk in blocked_actors:
        raise ValidationError("The requester, allocation creators, deposit recorders, courier and delivery actor cannot reject this reconciliation.")
    now = timezone.now()
    pending_allocations = list(item.allocations.filter(status=CODDepositAllocation.Status.PENDING))
    for allocation in pending_allocations:
        updated = CODDepositAllocation.objects.filter(
            pk=allocation.pk, status=CODDepositAllocation.Status.PENDING
        ).update(
            status=CODDepositAllocation.Status.REJECTED, approved_by=actor,
            approved_at=now, decision_note=("Released because reconciliation was rejected: " + note)[:500],
        )
        if updated != 1:
            raise ValidationError("A deposit allocation changed during rejection; refresh and review again.")
        CODDepositAllocationEvent.objects.create(
            allocation=allocation, action="rejected", actor=actor,
            note=("Released because reconciliation was rejected: " + note)[:500],
        )
    updated = CODReconciliation.objects.filter(
        pk=item.pk, status=CODReconciliation.Status.PENDING
    ).update(
        status=CODReconciliation.Status.REJECTED, approved_by=actor,
        approved_at=now, decision_note=note[:500],
    )
    if updated != 1:
        raise ValidationError("This COD reconciliation has already been reviewed; refresh the register.")
    CODReconciliationEvent.objects.create(reconciliation=item, action="rejected", actor=actor, note=note[:500])
    from group_finance.models import FinanceAuditEvent
    FinanceAuditEvent.objects.create(entity_type="cod_reconciliation", object_id=item.pk,
        action="rejected", actor=actor, note=note[:500],
        metadata={"order_id": item.declaration.order_id, "deposit_id": item.deposit_id})
    item.status = CODReconciliation.Status.REJECTED
    item.approved_by = actor
    item.approved_at = now
    item.decision_note = note[:500]
    return item


@transaction.atomic
def reverse_cod_deposit(*, deposit_id, actor, note):
    """Withdraw an unused deposit record without deleting its evidence.

    Allocated deposits cannot be reversed here. Approved payments require the
    formal payment reversal/refund workflow to keep accounting aligned.
    """
    deposit = CODDeposit.objects.select_for_update().get(pk=deposit_id)
    note = str(note or "").strip()
    if not note:
        raise ValidationError("A reason and supporting evidence reference are required.")
    if actor.pk == deposit.recorded_by_id:
        raise ValidationError("The deposit recorder cannot reverse their own deposit.")
    if deposit.status != CODDeposit.Status.RECORDED:
        raise ValidationError("Only an available recorded deposit can be reversed.")
    if CODDepositAllocation.objects.filter(
        deposit=deposit,
        status__in=[CODDepositAllocation.Status.PENDING, CODDepositAllocation.Status.APPROVED],
    ).exists():
        raise ValidationError(
            "This deposit has pending or approved allocations. Reject pending allocations first; "
            "approved allocations require the formal payment reversal/refund workflow."
        )
    updated = CODDeposit.objects.filter(
        pk=deposit.pk, status=CODDeposit.Status.RECORDED
    ).update(status=CODDeposit.Status.REVERSED)
    if updated != 1:
        raise ValidationError("This COD deposit is no longer available to reverse.")
    from .models import CODDepositEvent
    CODDepositEvent.objects.create(
        deposit=deposit, action="reversed", actor=actor, note=note[:500]
    )
    from group_finance.models import FinanceAuditEvent
    FinanceAuditEvent.objects.create(
        entity_type="cod_deposit", object_id=deposit.pk, action="reversed",
        actor=actor, note=note[:500],
        metadata={
            "provider": deposit.provider,
            "provider_reference": deposit.provider_reference,
            "amount": str(deposit.amount),
            "currency": deposit.currency,
        },
    )
    deposit.status = CODDeposit.Status.REVERSED
    return deposit


@transaction.atomic
def add_cod_deposit_allocation(*, reconciliation_id, deposit_id, amount, actor):
    """Reserve part of another verified deposit for an existing COD order."""
    item = CODReconciliation.objects.select_for_update().select_related(
        "declaration__order", "declaration__shipment", "declaration__courier"
    ).get(pk=reconciliation_id)
    deposit = CODDeposit.objects.select_for_update().get(pk=deposit_id)
    amount = Decimal(str(amount))
    if item.status != CODReconciliation.Status.PENDING:
        raise ValidationError("Only an open COD reconciliation accepts additional deposits.")
    if deposit.status != CODDeposit.Status.RECORDED:
        raise ValidationError("Only an available central deposit can be allocated.")
    if amount <= 0 or deposit.currency.upper() != item.currency.upper():
        raise ValidationError("Allocation must be positive and use the order currency.")
    declaration = item.declaration
    order = Order.objects.select_for_update().get(pk=declaration.order_id)
    proof = DeliveryProof.objects.filter(shipment=declaration.shipment).first()
    if (
        proof is None
        or declaration.shipment.status != Shipment.Status.DELIVERED
        or declaration.shipment.order_id != order.pk
        or order.payment_method != "cash_on_delivery"
    ):
        raise ValidationError("A delivered COD shipment and its delivery proof are required.")
    if not (
        declaration.declared_amount == declaration.expected_order_total == order.total
        and declaration.currency.upper() == declaration.expected_currency.upper() == order.currency.upper()
        and item.currency.upper() == order.currency.upper()
    ):
        raise ValidationError("The COD order total or currency changed; additional deposits cannot be allocated.")
    if deposit.deposited_at < declaration.collected_at:
        raise ValidationError("The central deposit cannot predate the courier's cash collection.")
    if Payment.objects.filter(order=order).exists():
        raise ValidationError("A payment record already exists for this COD order.")
    if not deposit.statement_evidence_reference.strip():
        raise ValidationError("Central bank/provider statement evidence is required.")
    if actor.pk in {declaration.courier_id, proof.recorded_by_id, deposit.recorded_by_id}:
        raise ValidationError("Courier, delivery actor and deposit recorder cannot create this allocation.")
    from django.db.models import Sum
    reserved = CODDepositAllocation.objects.filter(
        deposit=deposit,
        status__in=[CODDepositAllocation.Status.PENDING, CODDepositAllocation.Status.APPROVED],
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if reserved + amount > deposit.amount:
        raise ValidationError("Allocation exceeds the deposit's available balance.")
    order_reserved = item.allocations.filter(
        status__in=[CODDepositAllocation.Status.PENDING, CODDepositAllocation.Status.APPROVED]
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if order_reserved + amount > declaration.expected_order_total:
        raise ValidationError("Allocation would overfund the order.")
    if CODDepositAllocation.objects.filter(reconciliation=item, deposit=deposit).exists():
        raise ValidationError("This deposit is already linked to this reconciliation.")
    allocation = CODDepositAllocation.objects.create(
        reconciliation=item, deposit=deposit, amount=amount, currency=item.currency,
        created_by=actor, provider_reference_snapshot=deposit.provider_reference,
        statement_evidence_snapshot=deposit.statement_evidence_reference,
    )
    CODDepositAllocationEvent.objects.create(
        allocation=allocation, action="created", actor=actor,
        note="Additional deposit funds reserved pending independent approval.",
    )
    CODReconciliationEvent.objects.create(
        reconciliation=item, action="allocation_added", actor=actor,
        note="Additional central deposit allocation submitted.",
        metadata={"currency": item.currency, "amount": str(amount)},
    )
    return allocation


@transaction.atomic
def decide_cod_deposit_allocation(*, allocation_id, actor, decision, note=""):
    allocation_ref = CODDepositAllocation.objects.only(
        "reconciliation_id", "deposit_id"
    ).get(pk=allocation_id)
    CODReconciliation.objects.select_for_update().get(pk=allocation_ref.reconciliation_id)
    CODDeposit.objects.select_for_update().get(pk=allocation_ref.deposit_id)
    allocation = CODDepositAllocation.objects.select_for_update().select_related(
        "reconciliation__declaration__courier", "reconciliation__declaration__shipment",
        "deposit", "created_by"
    ).get(pk=allocation_id)
    note = str(note or "").strip()
    if allocation.reconciliation.status != CODReconciliation.Status.PENDING:
        raise ValidationError("Allocations can only be decided while their reconciliation remains pending.")
    if allocation.status != CODDepositAllocation.Status.PENDING:
        raise ValidationError("Only pending allocations can be decided.")
    if decision not in {"approve", "reject"}:
        raise ValidationError("Decision must be approve or reject.")
    if decision == "reject" and not note:
        raise ValidationError("A reason is required when rejecting an allocation.")
    declaration = allocation.reconciliation.declaration
    proof = DeliveryProof.objects.filter(shipment=declaration.shipment).first()
    prohibited = {
        allocation.created_by_id, allocation.deposit.recorded_by_id,
        declaration.courier_id, getattr(proof, "recorded_by_id", None),
        allocation.reconciliation.recorded_by_id,
    }
    if actor.pk in prohibited:
        raise ValidationError("Allocation creator, reconciliation requester, deposit recorder, courier and delivery actor cannot decide this allocation.")
    if allocation.deposit.status != CODDeposit.Status.RECORDED:
        raise ValidationError("The central deposit is reversed or unavailable.")
    if allocation.currency.upper() != allocation.deposit.currency.upper():
        raise ValidationError("Allocation and central deposit currencies do not match.")
    if allocation.deposit.deposited_at < declaration.collected_at:
        raise ValidationError("The central deposit cannot predate the courier's cash collection.")
    from django.db.models import Sum
    if decision == "approve":
        deposit_reserved = CODDepositAllocation.objects.filter(
            deposit=allocation.deposit,
            status__in=[CODDepositAllocation.Status.PENDING, CODDepositAllocation.Status.APPROVED],
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        order_reserved = allocation.reconciliation.allocations.filter(
            status__in=[CODDepositAllocation.Status.PENDING, CODDepositAllocation.Status.APPROVED],
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        if deposit_reserved > allocation.deposit.amount:
            raise ValidationError("Deposit reservations exceed the recorded central deposit.")
        if order_reserved > declaration.expected_order_total:
            raise ValidationError("Order reservations exceed the declared order total.")
        if allocation.deposit.destination_code not in _approved_destination_codes():
            raise ValidationError("The deposit destination is not currently an approved ETG central collection account.")
        if not allocation.statement_evidence_snapshot.strip():
            raise ValidationError("Independent bank/provider statement evidence is required.")
        status = CODDepositAllocation.Status.APPROVED
    else:
        status = CODDepositAllocation.Status.REJECTED
    now = timezone.now()
    updated = CODDepositAllocation.objects.filter(
        pk=allocation.pk, status=CODDepositAllocation.Status.PENDING
    ).update(status=status, approved_by=actor, approved_at=now, decision_note=note[:500])
    if updated != 1:
        raise ValidationError("This deposit allocation has already been reviewed; refresh the register.")
    CODDepositAllocationEvent.objects.create(
        allocation=allocation, action=status, actor=actor,
        note=note[:500] or "Allocation independently approved.",
    )
    from group_finance.models import FinanceAuditEvent
    FinanceAuditEvent.objects.create(
        entity_type="cod_deposit_allocation", object_id=allocation.pk,
        action=status, actor=actor, note=note[:500] or "Allocation independently approved.",
        metadata={"reconciliation_id": allocation.reconciliation_id,
                  "deposit_id": allocation.deposit_id, "amount": str(allocation.amount),
                  "currency": allocation.currency},
    )
    allocation.status = status
    allocation.approved_by = actor
    allocation.approved_at = now
    allocation.decision_note = note[:500]
    return allocation
