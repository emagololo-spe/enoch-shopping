from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Budget, Expense, FinanceAuditEvent


@transaction.atomic
def approve_budget(budget_id, actor):
    budget = Budget.objects.select_for_update().get(pk=budget_id)
    if budget.status != Budget.Status.DRAFT:
        raise ValidationError("Only draft budgets can be approved.")
    if budget.created_by_id == actor.pk:
        raise ValidationError("The budget creator cannot approve their own budget.")
    budget.status = Budget.Status.APPROVED
    budget.approved_by = actor
    budget.approved_at = timezone.now()
    budget.save(update_fields=["status", "approved_by", "approved_at"])
    FinanceAuditEvent.objects.create(
        entity_type="budget", object_id=budget.pk, action="approved",
        actor=actor, note="Budget approved for the stated period.",
        metadata={"amount": str(budget.amount), "currency": budget.currency},
    )
    return budget


@transaction.atomic
def review_expense(expense_id, actor, decision, note=""):
    expense = Expense.objects.select_for_update().get(pk=expense_id)
    if expense.status != Expense.Status.SUBMITTED:
        raise ValidationError("Only submitted expenses can be reviewed.")
    if expense.submitted_by_id == actor.pk:
        raise ValidationError("The expense submitter cannot review their own expense.")
    if decision not in {"approve", "reject"}:
        raise ValidationError("Decision must be approve or reject.")
    expense.status = Expense.Status.APPROVED if decision == "approve" else Expense.Status.REJECTED
    expense.reviewed_by = actor
    expense.reviewed_at = timezone.now()
    expense.review_note = note.strip()
    expense.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
    FinanceAuditEvent.objects.create(
        entity_type="expense", object_id=expense.pk, action=expense.status,
        actor=actor, note=expense.review_note,
        metadata={"amount": str(expense.amount), "currency": expense.currency},
    )
    return expense


@transaction.atomic
def settle_expense(expense_id, actor, payment_reference, evidence_reference):
    expense = Expense.objects.select_for_update().get(pk=expense_id)
    if expense.status != Expense.Status.APPROVED:
        raise ValidationError("Only approved expenses can be marked paid.")
    if expense.reviewed_by_id == actor.pk:
        raise ValidationError("The expense reviewer cannot settle the same expense.")
    payment_reference = payment_reference.strip()
    evidence_reference = evidence_reference.strip()
    if not payment_reference or not evidence_reference:
        raise ValidationError("Payment reference and evidence reference are required.")
    expense.status = Expense.Status.PAID
    expense.payment_reference = payment_reference
    expense.evidence_reference = evidence_reference
    expense.paid_by = actor
    expense.paid_at = timezone.now()
    expense.save(update_fields=[
        "status", "payment_reference", "evidence_reference",
        "paid_by", "paid_at", "updated_at",
    ])
    FinanceAuditEvent.objects.create(
        entity_type="expense", object_id=expense.pk, action="paid",
        actor=actor, note="Payment recorded with supporting evidence.",
        metadata={"amount": str(expense.amount), "currency": expense.currency},
    )
    return expense
