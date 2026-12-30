"""Controlled ETG payroll workflow.

This module records payroll approvals and externally evidenced settlements.
It deliberately does not initiate a bank or mobile-money transfer until a
verified disbursement provider and recipient onboarding are configured.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    EmployeePaymentProfile, FinanceAuditEvent, PayrollEvent, PayrollLine,
    PayrollRun, StaffCompensation,
)


def _require_active_staff_actor(actor):
    if not (
        actor and getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_staff", False)
    ):
        raise ValidationError("Only an active authenticated ETG staff member can perform payroll actions.")


@transaction.atomic
def approve_staff_compensation(compensation_id, actor):
    _require_active_staff_actor(actor)
    compensation = StaffCompensation.objects.select_for_update().select_related(
        "employee", "created_by"
    ).get(pk=compensation_id)
    if not compensation.is_active:
        raise ValidationError("Inactive compensation terms cannot be approved.")
    if not compensation.employee.is_active:
        raise ValidationError("Salary terms for inactive staff cannot be approved.")
    if compensation.approved_by_id:
        raise ValidationError("These salary terms have already been approved.")
    if compensation.created_by_id == actor.pk:
        raise ValidationError("The salary terms creator cannot approve their own entry.")
    compensation.approved_by = actor
    compensation.approved_at = timezone.now()
    compensation.save(update_fields=["approved_by", "approved_at", "updated_at"])
    FinanceAuditEvent.objects.create(
        entity_type="staff_compensation", object_id=compensation.pk,
        action="approved", actor=actor,
        note="Salary terms approved; they may be included in future payroll runs.",
        metadata={
            "employee_id": compensation.employee_id,
            "base_salary": str(compensation.base_salary),
            "currency": compensation.currency,
            "effective_from": compensation.effective_from.isoformat(),
        },
    )
    return compensation


@transaction.atomic
def create_payroll_run(*, period_start, period_end, pay_date, currency, actor):
    _require_active_staff_actor(actor)
    currency = str(currency or "UGX").strip().upper()
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        raise ValidationError("Use an uppercase three-letter payroll currency.")
    if period_end < period_start:
        raise ValidationError("Payroll period end must not be before its start.")
    if pay_date < period_end:
        raise ValidationError("Payroll pay date cannot precede the payroll period end.")
    if PayrollRun.objects.filter(
        period_start=period_start, period_end=period_end, currency=currency
    ).exists():
        raise ValidationError("A payroll run already exists for this period and currency.")

    terms = list(
        StaffCompensation.objects.select_for_update().select_related("employee").filter(
            is_active=True, approved_by__isnull=False,
            effective_from__lte=period_start, currency=currency,
            employee__is_staff=True, employee__is_active=True,
            employee__is_superuser=False,
        ).order_by("employee_id")
    )
    if not terms:
        raise ValidationError(
            "No approved active staff salary terms match this period and currency."
        )
    run = PayrollRun.objects.create(
        period_start=period_start, period_end=period_end, pay_date=pay_date,
        currency=currency, created_by=actor,
    )
    lines = [
        PayrollLine(
            run=run, employee=term.employee,
            gross_amount=term.base_salary,
            deductions=Decimal("0.00"),
            net_amount=term.base_salary,
            currency=currency,
        )
        for term in terms
    ]
    PayrollLine.objects.bulk_create(lines)
    run.total_amount = sum((line.net_amount for line in lines), Decimal("0.00"))
    run.save(update_fields=["total_amount"])
    PayrollEvent.objects.create(
        run=run, actor=actor, action="created",
        note="Draft payroll created from approved salary terms.",
        metadata={"line_count": len(lines), "currency": currency},
    )
    FinanceAuditEvent.objects.create(
        entity_type="payroll_run", object_id=run.pk, action="created",
        actor=actor, note="Draft payroll run created.",
        metadata={"total_amount": str(run.total_amount), "currency": currency,
                  "line_count": len(lines)},
    )
    return run


@transaction.atomic
def approve_payroll_run(run_id, actor):
    _require_active_staff_actor(actor)
    run = PayrollRun.objects.select_for_update().get(pk=run_id)
    if run.status != PayrollRun.Status.DRAFT:
        raise ValidationError("Only draft payroll runs can be approved.")
    if run.created_by_id == actor.pk:
        raise ValidationError("The payroll creator cannot approve the same payroll run.")
    lines = list(run.lines.select_related("employee").order_by("pk"))
    if not lines:
        raise ValidationError("An empty payroll run cannot be approved.")
    inactive = [
        line.employee_id for line in lines
        if not line.employee.is_active
        or not line.employee.is_staff
        or line.employee.is_superuser
    ]
    if inactive:
        raise ValidationError(
            "Payroll approval is blocked because one or more employees are no longer active ETG staff. "
            f"Employee IDs: {', '.join(map(str, inactive))}."
        )
    missing = [
        line.employee_id for line in lines
        if not EmployeePaymentProfile.objects.filter(
            user_id=line.employee_id, is_verified=True,
            provider_recipient_reference__gt="",
            verified_by__is_active=True, verified_by__is_staff=True,
            verified_by__is_superuser=False,
        ).exists()
    ]
    if missing:
        raise ValidationError(
            "Every employee must have a Finance-verified payout destination before payroll approval. "
            f"Missing employee IDs: {', '.join(map(str, missing))}."
        )
    run.status = PayrollRun.Status.APPROVED
    run.approved_by = actor
    run.approved_at = timezone.now()
    run.save(update_fields=["status", "approved_by", "approved_at"])
    PayrollEvent.objects.create(
        run=run, actor=actor, action="approved",
        note="Payroll approved after verifying all employee payout destinations.",
        metadata={"total_amount": str(run.total_amount), "line_count": len(lines)},
    )
    FinanceAuditEvent.objects.create(
        entity_type="payroll_run", object_id=run.pk, action="approved",
        actor=actor, note="Payroll approved for controlled settlement.",
        metadata={"total_amount": str(run.total_amount), "currency": run.currency},
    )
    return run


@transaction.atomic
def settle_payroll_line(*, line_id, actor, payment_reference, evidence_reference):
    _require_active_staff_actor(actor)
    line = PayrollLine.objects.select_for_update().select_related("run").get(pk=line_id)
    run = PayrollRun.objects.select_for_update().get(pk=line.run_id)
    if not isinstance(payment_reference, str) or not isinstance(evidence_reference, str):
        raise ValidationError("Payment and evidence references must be text.")
    payment_reference = payment_reference.strip()
    evidence_reference = evidence_reference.strip()
    for label, value in (
        ("Payment provider reference", payment_reference),
        ("Settlement evidence reference", evidence_reference),
    ):
        if not value:
            raise ValidationError("Payment provider reference and settlement evidence are required.")
        if len(value) > 180:
            raise ValidationError(f"{label} cannot exceed 180 characters.")
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValidationError(f"{label} cannot contain control characters.")
    if run.status not in {PayrollRun.Status.APPROVED, PayrollRun.Status.PROCESSING}:
        raise ValidationError("Only approved or processing payroll can be settled.")
    if run.approved_by_id == actor.pk or run.created_by_id == actor.pk:
        raise ValidationError("The payroll creator or approver cannot settle its payments.")
    if line.status != PayrollLine.Status.PENDING:
        raise ValidationError("This payroll line has already been settled.")
    if PayrollLine.objects.filter(payment_reference=payment_reference).exclude(pk=line.pk).exists():
        raise ValidationError("This payment reference has already been used.")
    profile = EmployeePaymentProfile.objects.filter(
        user=line.employee, is_verified=True,
        provider_recipient_reference__gt="",
        verified_by__is_active=True, verified_by__is_staff=True,
        verified_by__is_superuser=False,
    ).first()
    if not profile:
        raise ValidationError("Employee payout destination is not verified.")
    line.status = PayrollLine.Status.PAID
    line.payment_reference = payment_reference
    line.evidence_reference = evidence_reference
    line.paid_by = actor
    line.paid_at = timezone.now()
    line.save(update_fields=[
        "status", "payment_reference", "evidence_reference", "paid_by", "paid_at",
    ])
    all_paid = not run.lines.exclude(status=PayrollLine.Status.PAID).exists()
    run.status = PayrollRun.Status.PAID if all_paid else PayrollRun.Status.PROCESSING
    run.save(update_fields=["status"])
    PayrollEvent.objects.create(
        run=run, actor=actor, action="line_paid",
        note=f"Payroll line for employee #{line.employee_id} marked paid with external evidence.",
        metadata={"line_id": line.pk, "amount": str(line.net_amount),
                  "currency": line.currency, "payment_reference": payment_reference},
    )
    FinanceAuditEvent.objects.create(
        entity_type="payroll_line", object_id=line.pk, action="paid",
        actor=actor, note="External salary transfer evidence recorded.",
        metadata={"employee_id": line.employee_id, "amount": str(line.net_amount),
                  "currency": line.currency, "payment_reference": payment_reference,
                  "evidence_reference": evidence_reference},
    )
    if all_paid:
        PayrollEvent.objects.create(
            run=run, actor=actor, action="completed",
            note="All employee payroll lines have evidenced settlement.",
            metadata={"total_amount": str(run.total_amount)},
        )
    return line


@transaction.atomic
def deactivate_staff_compensation(compensation_id, actor):
    _require_active_staff_actor(actor)
    compensation = StaffCompensation.objects.select_for_update().get(pk=compensation_id)
    if not compensation.is_active:
        raise ValidationError("These salary terms are already inactive.")
    compensation.is_active = False
    compensation.save(update_fields=["is_active", "updated_at"])
    FinanceAuditEvent.objects.create(
        entity_type="staff_compensation", object_id=compensation.pk,
        action="deactivated", actor=actor,
        note="Salary terms deactivated to allow a new effective compensation record.",
        metadata={"employee_id": compensation.employee_id,
                  "base_salary": str(compensation.base_salary),
                  "currency": compensation.currency},
    )
    return compensation
