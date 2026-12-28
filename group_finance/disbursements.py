"""Preparation and maker-checker approval for provider-neutral disbursements.

No provider network call is made in this module. Submission is deliberately
separate and remains disabled until verified Uganda provider contracts and
sandbox credentials are available.
"""
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import DisbursementEvent, DisbursementInstruction


def _provider_code(name):
    value = str(name or "").strip().lower().replace(" ", "_").replace("-", "_")
    if value in {"mtn", "mtn_momo", "mtn_mobile_money"}:
        return "mtn_momo"
    if value in {"airtel", "airtel_money", "airtel_momo"}:
        return "airtel_money"
    raise ValidationError("Only verified MTN MoMo or Airtel Money destinations can enter the automated disbursement queue.")


def _active_finance_actor(actor):
    if not actor or not actor.is_authenticated or not actor.is_active or not actor.is_staff or actor.is_superuser:
        raise ValidationError("An active ETG Finance staff account is required.")


def _source_snapshot(source_kind, source_id):
    if source_kind == DisbursementInstruction.SourceKind.SELLER_PAYOUT:
        from sellers.models import SellerPayout
        payout = SellerPayout.objects.select_for_update().select_related(
            "seller__payout_destination"
        ).get(pk=source_id)
        destination = getattr(payout.seller, "payout_destination", None)
        if payout.status != SellerPayout.Status.PROCESSING or not payout.reviewed_by_id or not payout.reviewed_at:
            raise ValidationError("Seller payout must have passed Finance review before disbursement preparation.")
        if not destination or destination.status != "verified" or not destination.verified_at:
            raise ValidationError("Seller payout destination is not currently Finance-verified.")
        if payout.destination_verified_at != destination.verified_at:
            raise ValidationError("Seller payout destination was changed or re-verified after this payout request.")
        return {
            "reference": f"seller-payout:{payout.pk}",
            "amount": payout.amount,
            "currency": payout.currency,
            "provider": _provider_code(destination.provider_name),
            "recipient_reference": destination.provider_recipient_reference,
            "recipient_masked": destination.masked_destination,
            "recipient_verified_at": destination.verified_at,
        }

    if source_kind == DisbursementInstruction.SourceKind.COURIER_EARNING:
        from shipping.models import CourierEarning, CourierPayoutDestination
        earning = CourierEarning.objects.select_for_update().get(pk=source_id)
        destination = CourierPayoutDestination.objects.select_for_update().filter(
            user_id=earning.courier_user_id
        ).first()
        if earning.status != CourierEarning.Status.APPROVED or not earning.amount or not earning.currency:
            raise ValidationError("Courier earning must be approved and have a verified amount before disbursement preparation.")
        if not destination or destination.status != CourierPayoutDestination.Status.VERIFIED or not destination.verified_at:
            raise ValidationError("Courier payout destination is not currently Finance-verified.")
        return {
            "reference": f"courier-earning:{earning.pk}",
            "amount": earning.amount,
            "currency": earning.currency,
            "provider": _provider_code(destination.provider_name),
            "recipient_reference": destination.provider_recipient_reference,
            "recipient_masked": destination.masked_destination,
            "recipient_verified_at": destination.verified_at,
        }

    if source_kind == DisbursementInstruction.SourceKind.PAYROLL_LINE:
        from .models import EmployeePaymentProfile, PayrollLine, PayrollRun
        line = PayrollLine.objects.select_for_update().select_related("run").get(pk=source_id)
        profile = EmployeePaymentProfile.objects.select_for_update().filter(
            user_id=line.employee_id
        ).first()
        if line.status != PayrollLine.Status.PENDING or line.run.status not in {
            PayrollRun.Status.APPROVED, PayrollRun.Status.PROCESSING,
        }:
            raise ValidationError("Payroll line must belong to an approved, unsettled payroll run.")
        if not profile or not profile.is_verified or not profile.verified_at:
            raise ValidationError("Employee payroll destination is not currently Finance-verified.")
        provider = {
            EmployeePaymentProfile.Method.MTN_MOMO: "mtn_momo",
            EmployeePaymentProfile.Method.AIRTEL_MONEY: "airtel_money",
        }.get(profile.method)
        if not provider:
            raise ValidationError("Automated bank disbursement is not enabled; use an approved provider adapter.")
        return {
            "reference": f"payroll-line:{line.pk}",
            "amount": line.net_amount,
            "currency": line.currency,
            "provider": provider,
            "recipient_reference": profile.provider_recipient_reference,
            "recipient_masked": profile.masked_destination,
            "recipient_verified_at": profile.verified_at,
        }

    raise ValidationError("Unsupported disbursement source type.")


@transaction.atomic
def prepare_disbursement_instruction(*, source_kind, source_id, actor, idempotency_key=None):
    """Snapshot one approved payable source into an awaiting-approval instruction."""
    _active_finance_actor(actor)
    try:
        snapshot = _source_snapshot(source_kind, source_id)
    except (ValueError, TypeError) as exc:
        raise ValidationError("Invalid disbursement source.") from exc
    key = str(idempotency_key or uuid.uuid4()).strip()
    if not key or len(key) > 100:
        raise ValidationError("A valid idempotency key of at most 100 characters is required.")
    if DisbursementInstruction.objects.filter(
        source_kind=source_kind, source_id=source_id
    ).exists():
        raise ValidationError("A disbursement instruction already exists for this payable source.")
    instruction = DisbursementInstruction.objects.create(
        source_kind=source_kind,
        source_id=source_id,
        source_reference=snapshot["reference"],
        amount=snapshot["amount"],
        currency=str(snapshot["currency"]).upper(),
        provider=snapshot["provider"],
        recipient_reference=snapshot["recipient_reference"],
        recipient_masked=snapshot["recipient_masked"],
        recipient_verified_at=snapshot["recipient_verified_at"],
        idempotency_key=key,
        created_by=actor,
    )
    DisbursementEvent.objects.create(
        instruction=instruction, action="prepared", actor=actor,
        detail="Immutable source and verified-recipient snapshot prepared; no provider request sent.",
    )
    return instruction


@transaction.atomic
def approve_disbursement_instruction(*, instruction_id, actor):
    """Approve an instruction independently; never sends money."""
    _active_finance_actor(actor)
    instruction = DisbursementInstruction.objects.select_for_update().get(pk=instruction_id)
    if instruction.status != DisbursementInstruction.Status.AWAITING_APPROVAL:
        raise ValidationError("Only an instruction awaiting approval can be approved.")
    if instruction.created_by_id == actor.pk:
        raise ValidationError("The instruction creator cannot approve their own disbursement.")
    current = _source_snapshot(instruction.source_kind, instruction.source_id)
    for field in ("amount", "currency", "provider", "recipient_reference", "recipient_masked", "recipient_verified_at"):
        expected = instruction.currency if field == "currency" else getattr(instruction, field)
        actual = str(current[field]).upper() if field == "currency" else current[field]
        if actual != expected:
            raise ValidationError("The payable amount or verified destination changed; cancel and prepare a new instruction.")
    instruction.status = DisbursementInstruction.Status.APPROVED
    instruction.approved_by = actor
    instruction.approved_at = timezone.now()
    instruction.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    DisbursementEvent.objects.create(
        instruction=instruction, action="approved", actor=actor,
        detail="Independent Finance approval recorded; provider submission is not enabled.",
    )
    return instruction
