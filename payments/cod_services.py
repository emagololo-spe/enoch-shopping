"""Controlled COD cash declaration and Finance reconciliation services."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from orders.models import Order
from shipping.models import CourierEarning, DeliveryProof, Shipment
from .models import (
    CODCashDeclaration, CODDeposit, CODReconciliation, CODReconciliationEvent,
    Payment,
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
def create_cod_reconciliation(*, actor, declaration_id, deposit_id):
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
    if deposit.amount != declaration.declared_amount or deposit.currency.upper() != declaration.currency.upper():
        raise ValidationError("Deposit amount and currency must exactly match the courier declaration.")
    if deposit.deposited_at < declaration.collected_at:
        raise ValidationError("The central deposit cannot predate the courier's cash collection.")
    if actor.pk in {declaration.courier_id, proof.recorded_by_id, deposit.recorded_by_id}:
        raise ValidationError("The courier, delivery actor and deposit recorder cannot create the reconciliation request.")
    if Payment.objects.filter(order=order).exists():
        raise ValidationError("A payment record already exists for this order; reconcile it before proceeding.")
    item = CODReconciliation.objects.create(
        declaration=declaration, deposit=deposit, matched_amount=deposit.amount,
        currency=deposit.currency.upper(), recorded_by=actor,
    )
    CODReconciliationEvent.objects.create(
        reconciliation=item, action="submitted", actor=actor,
        note="Exact courier declaration and central deposit match submitted for independent approval.",
        metadata={"currency": item.currency, "amount": str(item.matched_amount)},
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
    if deposit.status != CODDeposit.Status.RECORDED:
        raise ValidationError("The central deposit is reversed or unavailable.")
    order = Order.objects.select_for_update().get(pk=declaration.order_id)
    proof = DeliveryProof.objects.filter(shipment=declaration.shipment).first()
    if (
        proof is None
        or declaration.shipment.status != Shipment.Status.DELIVERED
        or declaration.shipment.order_id != order.pk
        or order.payment_method != "cash_on_delivery"
    ):
        raise ValidationError("The COD order, delivered shipment and delivery proof must still match.")
    earning = CourierEarning.objects.select_for_update().filter(
        shipment=declaration.shipment,
        courier_user=declaration.courier,
        status=CourierEarning.Status.ON_HOLD,
    ).first()
    if earning is None:
        raise ValidationError("The declaring courier must still have the held earning for this delivered shipment.")
    if actor.pk in {item.recorded_by_id, deposit.recorded_by_id, declaration.courier_id, proof.recorded_by_id}:
        raise ValidationError("The reconciliation requester, deposit recorder, courier and delivery actor cannot approve.")
    if deposit.destination_code not in _approved_destination_codes():
        raise ValidationError("The deposit destination is not currently an approved ETG central collection account.")
    if not deposit.statement_evidence_reference.strip():
        raise ValidationError("Independent bank or provider statement evidence is required.")
    if deposit.deposited_at < declaration.collected_at:
        raise ValidationError("The central deposit timestamp cannot predate cash collection.")
    if not (
        declaration.declared_amount == declaration.expected_order_total == deposit.amount == order.total
        and declaration.currency.upper() == declaration.expected_currency.upper() == deposit.currency.upper() == order.currency.upper()
    ):
        raise ValidationError("The order, courier declaration and deposit do not match exactly.")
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
    CODReconciliation.objects.filter(
        pk=item.pk, status=CODReconciliation.Status.PENDING
    ).update(
        status=CODReconciliation.Status.APPROVED, approved_by=actor,
        approved_at=now, decision_note=str(note or "").strip()[:500], payment=payment,
    )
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
    proof = DeliveryProof.objects.filter(shipment=item.declaration.shipment).first()
    if not note:
        raise ValidationError("A reason is required when rejecting a reconciliation.")
    if actor.pk in {item.recorded_by_id, item.deposit.recorded_by_id, item.declaration.courier_id, getattr(proof, "recorded_by_id", None)}:
        raise ValidationError("The requester, deposit recorder, courier and delivery actor cannot reject this reconciliation.")
    now = timezone.now()
    CODReconciliation.objects.filter(pk=item.pk, status=CODReconciliation.Status.PENDING).update(
        status=CODReconciliation.Status.REJECTED, approved_by=actor, approved_at=now, decision_note=note[:500],
    )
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
    if CODReconciliation.objects.filter(deposit=deposit).exists():
        raise ValidationError(
            "This deposit has a reconciliation record. Resolve or reject that record first; "
            "approved payments require the formal reversal workflow."
        )
    CODDeposit.objects.filter(pk=deposit.pk, status=CODDeposit.Status.RECORDED).update(
        status=CODDeposit.Status.REVERSED
    )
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
