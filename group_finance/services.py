from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .models import AccountingPeriod, Budget, Expense, FinanceAuditEvent, LedgerPostingMap, JournalEntry, JournalLine


@transaction.atomic
def approve_budget(budget_id, actor):
    budget = Budget.objects.select_for_update().get(pk=budget_id)
    if budget.status != Budget.Status.DRAFT:
        raise ValidationError("Only draft budgets can be approved.")
    if budget.created_by_id == actor.pk:
        raise ValidationError("The budget creator cannot approve their own budget.")
    if not budget.division.is_active:
        raise ValidationError("A budget for an inactive division cannot be approved.")
    if budget.category_id and not budget.category.is_active:
        raise ValidationError("A budget with an inactive expense category cannot be approved.")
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
    if not isinstance(decision, str) or decision not in {"approve", "reject"}:
        raise ValidationError("Decision must be approve or reject.")
    if note is None:
        note = ""
    if not isinstance(note, str):
        raise ValidationError("Review note must be plain text.")
    note = note.strip()
    if decision == "reject" and not note:
        raise ValidationError("A reason is required when rejecting an expense.")
    expense.status = Expense.Status.APPROVED if decision == "approve" else Expense.Status.REJECTED
    expense.reviewed_by = actor
    expense.reviewed_at = timezone.now()
    expense.review_note = note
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
    if not isinstance(payment_reference, str) or not isinstance(evidence_reference, str):
        raise ValidationError("Payment and evidence references must be plain text.")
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
    post_finance_source("paid_expense", expense, actor)
    FinanceAuditEvent.objects.create(
        entity_type="expense", object_id=expense.pk, action="paid",
        actor=actor, note="Payment recorded with supporting evidence.",
        metadata={"amount": str(expense.amount), "currency": expense.currency},
    )
    return expense


@transaction.atomic
def review_income_record(record_id, actor, decision, note=""):
    from django.utils import timezone
    from .models import IncomeRecord

    record = IncomeRecord.objects.select_for_update().get(pk=record_id)
    if record.status != IncomeRecord.Status.RECORDED:
        raise ValidationError("Only recorded income can be reviewed.")
    if record.recorded_by_id == actor.pk:
        raise ValidationError("The person recording income cannot verify or reject it.")
    if not isinstance(decision, str) or decision not in {"verify", "reject"}:
        raise ValidationError("Decision must be verify or reject.")
    if note is not None and not isinstance(note, str):
        raise ValidationError("Verification note must be plain text.")
    note = (note or "").strip()
    if decision == "verify" and not record.evidence_reference.strip():
        raise ValidationError("Evidence reference is required before income can be verified.")
    if decision == "reject" and not note:
        raise ValidationError("A reason is required when rejecting an income record.")
    new_status = IncomeRecord.Status.VERIFIED if decision == "verify" else IncomeRecord.Status.REJECTED
    updated = IncomeRecord.objects.filter(
        pk=record.pk, status=IncomeRecord.Status.RECORDED
    ).update(
        status=new_status, verified_by=actor, verified_at=timezone.now(), verification_note=note
    )
    if updated != 1:
        raise ValidationError("This income record has already been reviewed; refresh the register.")
    record.refresh_from_db()
    if record.status == IncomeRecord.Status.VERIFIED:
        post_finance_source("verified_income", record, actor)
    FinanceAuditEvent.objects.create(
        entity_type="income", object_id=record.pk, action=new_status, actor=actor, note=note,
        metadata={"division": record.division.code, "amount": str(record.amount),
                  "currency": record.currency, "source_reference": record.source_reference,
                  "evidence_reference": record.evidence_reference},
    )
    return record

@transaction.atomic
def review_asset_event(event_id, actor, decision, note=""):
    """Review one asset event and append its audit record in one transaction."""
    from .models import AssetEvent

    event = AssetEvent.objects.select_for_update().get(pk=event_id)
    if event.status != AssetEvent.Status.PENDING:
        raise ValidationError("Only pending asset events can be reviewed.")
    if event.submitted_by_id == actor.pk:
        raise ValidationError("The person submitting an asset event cannot review it.")
    if not isinstance(decision, str) or decision not in {"approve", "reject"}:
        raise ValidationError("Decision must be approve or reject.")
    if note is not None and not isinstance(note, str):
        raise ValidationError("Review note must be plain text.")
    note = (note or "").strip()
    if decision == "reject" and not note:
        raise ValidationError("A reason is required when rejecting an asset event.")
    new_status = AssetEvent.Status.APPROVED if decision == "approve" else AssetEvent.Status.REJECTED
    updated = AssetEvent.objects.filter(
        pk=event.pk, status=AssetEvent.Status.PENDING
    ).update(
        status=new_status, reviewed_by=actor, reviewed_at=timezone.now(), review_note=note
    )
    if updated != 1:
        raise ValidationError("This asset event has already been reviewed; refresh the register.")
    event.refresh_from_db()
    FinanceAuditEvent.objects.create(
        entity_type="asset_event", object_id=event.pk, action=new_status, actor=actor, note=note,
        metadata={
            "asset_tag": event.asset.asset_tag, "event_type": event.event_type,
            "source_reference": event.source_reference, "evidence_reference": event.evidence_reference,
        },
    )
    return event


@transaction.atomic
def post_journal_entry(journal_id, actor):
    from decimal import Decimal
    from .models import JournalEntry, JournalLine

    journal = JournalEntry.objects.select_for_update().get(pk=journal_id)
    if journal.status != JournalEntry.Status.DRAFT:
        raise ValidationError("Only draft journal entries can be posted.")
    period = AccountingPeriod.objects.select_for_update().filter(
        start_date__lte=journal.entry_date, end_date__gte=journal.entry_date,
    ).first()
    if period and period.status == AccountingPeriod.Status.CLOSED:
        raise ValidationError(f"Accounting period {period.code} is closed; post a reversal or use an open period.")
    lines = list(JournalLine.objects.select_related("account").filter(journal=journal))
    if len(lines) < 2:
        raise ValidationError("A journal needs at least two lines.")
    if any(not line.account.is_active for line in lines):
        raise ValidationError("All journal accounts must be active.")
    debit_total = sum((line.debit for line in lines), Decimal("0.00"))
    credit_total = sum((line.credit for line in lines), Decimal("0.00"))
    if debit_total <= 0 or debit_total != credit_total:
        raise ValidationError("Journal debits and credits must be equal and greater than zero.")
    journal.status = JournalEntry.Status.POSTED
    journal.posted_by = actor
    journal.posted_at = timezone.now()
    journal.save(update_fields=["status", "posted_by", "posted_at"])
    FinanceAuditEvent.objects.create(
        entity_type="journal", object_id=journal.pk, action="posted", actor=actor,
        note="Balanced journal entry posted to the ETG general ledger.",
        metadata={
            "reference": journal.reference, "currency": journal.currency,
            "debit_total": str(debit_total), "credit_total": str(credit_total),
            "line_count": len(lines),
        },
    )
    return journal


@transaction.atomic
def close_accounting_period(period_id, actor, retained_earnings_account_id):
    if not (
        getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_staff", False)
    ):
        raise ValidationError("Only active, authenticated Finance staff can close an accounting period.")
    period = AccountingPeriod.objects.select_for_update().get(pk=period_id)
    if period.status != AccountingPeriod.Status.OPEN:
        raise ValidationError("Only open accounting periods can be closed.")
    if JournalEntry.objects.filter(
        entry_date__gte=period.start_date, entry_date__lte=period.end_date,
        status=JournalEntry.Status.DRAFT,
    ).exists():
        raise ValidationError("Resolve or delete all draft journals in this period before closing it.")

    from .models import LedgerAccount
    retained = LedgerAccount.objects.select_for_update().filter(
        pk=retained_earnings_account_id, is_active=True,
        account_type=LedgerAccount.AccountType.EQUITY,
    ).first()
    if not retained:
        raise ValidationError("Select an active equity account for retained earnings.")

    rows = list(
        JournalLine.objects.filter(
            journal__status=JournalEntry.Status.POSTED,
            journal__entry_date__gte=period.start_date,
            journal__entry_date__lte=period.end_date,
            account__account_type__in=[
                LedgerAccount.AccountType.INCOME, LedgerAccount.AccountType.EXPENSE,
            ],
        ).values(
            "journal__currency", "account_id", "account__account_type",
        ).annotate(debits=Sum("debit"), credits=Sum("credit")).order_by(
            "journal__currency", "account_id",
        )
    )
    by_currency = {}
    for row in rows:
        bucket = by_currency.setdefault(row["journal__currency"], [])
        debit = row["debits"] or Decimal("0.00")
        credit = row["credits"] or Decimal("0.00")
        if debit == credit:
            continue
        if row["account__account_type"] == LedgerAccount.AccountType.INCOME:
            debit_to_close, credit_to_close = (credit - debit, Decimal("0.00")) if credit > debit else (Decimal("0.00"), debit - credit)
        else:
            debit_to_close, credit_to_close = (Decimal("0.00"), debit - credit) if debit > credit else (credit - debit, Decimal("0.00"))
        if debit_to_close or credit_to_close:
            bucket.append((row["account_id"], debit_to_close, credit_to_close))

    closing_refs = []
    for currency, balances in sorted(by_currency.items()):
        debit_total = sum((row[1] for row in balances), Decimal("0.00"))
        credit_total = sum((row[2] for row in balances), Decimal("0.00"))
        if not balances:
            continue
        journal = JournalEntry.objects.create(
            reference=f"ETG-CLOSE-{period.code}-{currency}",
            entry_date=period.end_date,
            description=f"Close income and expense accounts for {period.code}",
            currency=currency,
            is_closing_entry=True,
            created_by=actor,
        )
        lines = [
            JournalLine(
                journal=journal, account_id=account_id, debit=debit, credit=credit,
                memo=f"Period close {period.code}",
            )
            for account_id, debit, credit in balances
        ]
        if debit_total > credit_total:
            lines.append(JournalLine(
                journal=journal, account=retained, debit=Decimal("0.00"),
                credit=debit_total - credit_total,
                memo=f"Transfer net profit for {period.code}",
            ))
        elif credit_total > debit_total:
            lines.append(JournalLine(
                journal=journal, account=retained, debit=credit_total - debit_total,
                credit=Decimal("0.00"),
                memo=f"Transfer net loss for {period.code}",
            ))
        JournalLine.objects.bulk_create(lines)
        post_journal_entry(journal.pk, actor)
        closing_refs.append(journal.reference)

    period.status = AccountingPeriod.Status.CLOSED
    period._closing_via_service = True
    period.closed_by = actor
    period.closed_at = timezone.now()
    period.retained_earnings_account = retained
    period.save(update_fields=["status", "closed_by", "closed_at", "retained_earnings_account"])
    FinanceAuditEvent.objects.create(
        entity_type="accounting_period", object_id=period.pk, action="closed",
        actor=actor,
        note="Accounting period closed; income and expense balances transferred by currency.",
        metadata={
            "code": period.code, "start_date": period.start_date.isoformat(),
            "end_date": period.end_date.isoformat(),
            "retained_earnings_account": retained.code,
            "closing_journals": closing_refs,
        },
    )
    return period, closing_refs


@transaction.atomic
def post_finance_source(source_type, source, actor):
    """Create and post one balanced journal for a verified income or paid expense."""
    from decimal import Decimal
    from .models import IncomeRecord

    allowed = {
        LedgerPostingMap.SourceType.VERIFIED_INCOME: IncomeRecord,
        LedgerPostingMap.SourceType.PAID_EXPENSE: Expense,
    }
    source_model = allowed.get(source_type)
    if source_model is None or not isinstance(source, source_model):
        raise ValidationError("Unsupported finance source for automatic ledger posting.")
    source = source_model.objects.select_for_update().get(pk=source.pk)
    if source_type == LedgerPostingMap.SourceType.VERIFIED_INCOME:
        if source.status != IncomeRecord.Status.VERIFIED or not source.evidence_reference.strip():
            raise ValidationError("Only independently verified, evidenced income can be posted.")
        entry_date = source.income_date
        description = f"Verified income: {source.description}"[:240]
    else:
        if source.status != Expense.Status.PAID or not source.payment_reference.strip() or not source.evidence_reference.strip():
            raise ValidationError("Only evidenced paid expenses can be posted.")
        entry_date = source.expense_date
        description = f"Paid expense: {source.description}"[:240]

    reference = f"AUTO-{source_type.upper()}-{source.pk}"
    existing = JournalEntry.objects.filter(reference=reference).first()
    if existing:
        if existing.status != JournalEntry.Status.POSTED:
            raise ValidationError("An automatic source journal exists but is not posted; staff review is required.")
        return existing

    try:
        mapping = LedgerPostingMap.objects.select_for_update().select_related("debit_account", "credit_account").get(
            source_type=source_type, is_active=True
        )
    except LedgerPostingMap.DoesNotExist:
        raise ValidationError(f"Configure an active {source_type} ledger posting map before completing this action.")
    if not mapping.debit_account.is_active or not mapping.credit_account.is_active:
        raise ValidationError("Both mapped ledger accounts must remain active.")
    journal = JournalEntry.objects.create(
        reference=reference, entry_date=entry_date, description=description,
        currency=source.currency, created_by=actor,
    )
    amount = source.amount.quantize(Decimal("0.01"))
    JournalLine.objects.bulk_create([
        JournalLine(journal=journal, account=mapping.debit_account, debit=amount,
                    credit=Decimal("0.00"), memo=f"Source {source_type} #{source.pk}"),
        JournalLine(journal=journal, account=mapping.credit_account, debit=Decimal("0.00"),
                    credit=amount, memo=f"Source {source_type} #{source.pk}"),
    ])
    return post_journal_entry(journal.pk, actor)


@transaction.atomic
def post_marketplace_commission_entry(commission_entry, actor):
    """Recognise gross marketplace proceeds, platform commission and seller payable."""
    from decimal import Decimal
    from commissions.models import CommissionEntry
    from .models import MarketplaceCommissionPostingMap

    entry = CommissionEntry.objects.select_for_update().select_related("order_item__order").get(pk=commission_entry.pk)
    reference = f"AUTO-MARKETPLACE-COMMISSION-{entry.pk}"
    existing = JournalEntry.objects.filter(reference=reference).first()
    if existing:
        if existing.status != JournalEntry.Status.POSTED:
            raise ValidationError("A marketplace commission journal exists but is not posted; staff review is required.")
        return existing
    if entry.gross_amount <= 0 or entry.seller_net_amount < 0 or entry.commission_amount < 0:
        raise ValidationError("Commission snapshot contains invalid monetary amounts.")
    if entry.gross_amount != entry.seller_net_amount + entry.commission_amount:
        raise ValidationError("Commission snapshot does not reconcile to gross order-item value.")
    try:
        mapping = MarketplaceCommissionPostingMap.objects.select_for_update().select_related(
            "clearing_asset_account", "commission_income_account", "seller_payable_account"
        ).get(is_active=True)
    except MarketplaceCommissionPostingMap.DoesNotExist:
        raise ValidationError("Configure an active marketplace commission posting map before accepting seller orders.")
    accounts = (mapping.clearing_asset_account, mapping.commission_income_account, mapping.seller_payable_account)
    if any(not account.is_active for account in accounts):
        raise ValidationError("All marketplace posting accounts must remain active.")
    journal = JournalEntry.objects.create(
        reference=reference, entry_date=entry.order_item.order.created_at.date(),
        description=f"Marketplace order item {entry.order_item_id} commission recognition",
        currency=entry.currency, created_by=actor,
    )
    lines = [
        JournalLine(journal=journal, account=mapping.clearing_asset_account,
                    debit=entry.gross_amount, credit=Decimal("0.00"),
                    memo=f"Gross marketplace proceeds for {entry.order_reference}"),
        JournalLine(journal=journal, account=mapping.seller_payable_account,
                    debit=Decimal("0.00"), credit=entry.seller_net_amount,
                    memo=f"Seller liability for {entry.order_reference}"),
    ]
    if entry.commission_amount > 0:
        lines.append(JournalLine(
            journal=journal, account=mapping.commission_income_account,
            debit=Decimal("0.00"), credit=entry.commission_amount,
            memo=f"Platform commission for {entry.order_reference}",
        ))
    JournalLine.objects.bulk_create(lines)
    return post_journal_entry(journal.pk, actor)


@transaction.atomic
def post_marketplace_refund_adjustment(adjustment, actor):
    """Reverse the original marketplace commission journal after confirmed refund evidence."""
    from decimal import Decimal
    from commissions.models import RefundAdjustment

    adjustment = RefundAdjustment.objects.select_for_update().select_related(
        "commission_entry__order_item__order"
    ).get(pk=adjustment.pk)
    reference = f"AUTO-MARKETPLACE-REFUND-{adjustment.pk}"
    existing = JournalEntry.objects.filter(reference=reference).first()
    if existing:
        if existing.status != JournalEntry.Status.POSTED:
            raise ValidationError("A marketplace refund journal exists but is not posted; staff review is required.")
        return existing

    original_reference = f"AUTO-MARKETPLACE-COMMISSION-{adjustment.commission_entry_id}"
    original = JournalEntry.objects.filter(reference=original_reference, status=JournalEntry.Status.POSTED).first()
    if not original:
        raise ValidationError("The original marketplace commission journal is missing; finance review is required before refund completion.")
    original_lines = list(JournalLine.objects.select_related("account").filter(journal=original))
    accounts = {line.account.account_type: line.account for line in original_lines}
    clearing = accounts.get("asset")
    seller_payable = accounts.get("liability")
    commission_income = accounts.get("income")
    if not clearing or not seller_payable:
        raise ValidationError("The original marketplace journal is missing clearing or seller liability accounts.")
    if adjustment.commission_reversal_amount > 0 and not commission_income:
        raise ValidationError("The original marketplace journal has no commission income account to reverse.")
    if adjustment.currency != original.currency:
        raise ValidationError("Refund currency does not match the original marketplace journal.")

    journal = JournalEntry.objects.create(
        reference=reference,
        entry_date=adjustment.created_at.date(),
        description=f"Confirmed marketplace refund reversal {adjustment.refund_reference}"[:240],
        currency=adjustment.currency,
        created_by=actor,
    )
    lines = [
        JournalLine(
            journal=journal, account=clearing,
            debit=Decimal("0.00"), credit=adjustment.refunded_gross_amount,
            memo=f"Reverse gross proceeds for {adjustment.refund_reference}",
        ),
    ]
    if adjustment.seller_net_reversal_amount > 0:
        lines.append(JournalLine(
            journal=journal, account=seller_payable,
            debit=adjustment.seller_net_reversal_amount, credit=Decimal("0.00"),
            memo=f"Reduce seller liability for {adjustment.refund_reference}",
        ))
    if adjustment.commission_reversal_amount > 0:
        lines.append(JournalLine(
            journal=journal, account=commission_income,
            debit=adjustment.commission_reversal_amount, credit=Decimal("0.00"),
            memo=f"Reverse platform commission for {adjustment.refund_reference}",
        ))
    JournalLine.objects.bulk_create(lines)
    return post_journal_entry(journal.pk, actor)


@transaction.atomic
def settle_seller_payout(payout_id, actor):
    """Post a seller payout only against reconciled, already-posted seller liabilities."""
    from decimal import Decimal
    from commissions.models import CommissionEntry, RefundAdjustment
    from sellers.models import SellerPayout
    from .models import MarketplaceCommissionPostingMap

    payout = SellerPayout.objects.select_for_update().select_related("seller").get(pk=payout_id)
    if payout.status != SellerPayout.Status.PAID or payout.settled_by_id != actor.pk:
        raise ValidationError("Only the recorded payout settlement actor can post a paid payout.")
    if not all((payout.provider_reference.strip(), payout.settlement_evidence_reference.strip(),
                payout.refund_reconciliation_reference.strip(), payout.settled_at)):
        raise ValidationError("A paid payout requires provider, settlement, refund reconciliation and audit evidence.")
    reference = f"AUTO-SELLER-PAYOUT-{payout.pk}"
    existing = JournalEntry.objects.filter(reference=reference).first()
    if existing:
        if existing.status != JournalEntry.Status.POSTED:
            raise ValidationError("A seller payout journal exists but is not posted; staff review is required.")
        return existing

    entries = list(CommissionEntry.objects.select_for_update().filter(
        seller=payout.seller, currency=payout.currency, status=CommissionEntry.Status.APPROVED
    ))
    if not entries:
        raise ValidationError("No approved seller commission entries exist for this payout.")
    entry_ids = [entry.pk for entry in entries]
    mapping = MarketplaceCommissionPostingMap.objects.select_for_update().select_related(
        "clearing_asset_account", "seller_payable_account"
    ).filter(is_active=True).first()
    if not mapping or not mapping.clearing_asset_account.is_active or not mapping.seller_payable_account.is_active:
        raise ValidationError("An active marketplace clearing and seller payable mapping is required.")
    for entry in entries:
        original = JournalEntry.objects.filter(
            reference=f"AUTO-MARKETPLACE-COMMISSION-{entry.pk}", status=JournalEntry.Status.POSTED
        ).first()
        if not original:
            raise ValidationError("An approved seller earning has no posted original journal; finance review is required.")
        original_lines = list(JournalLine.objects.filter(journal=original).select_related("account"))
        if not any(line.account_id == mapping.seller_payable_account_id and line.credit == entry.seller_net_amount for line in original_lines):
            raise ValidationError("Seller payable account mapping differs from the original commission journal.")
        if not any(line.account_id == mapping.clearing_asset_account_id and line.debit == entry.gross_amount for line in original_lines):
            raise ValidationError("Clearing account mapping differs from the original commission journal.")

    refunds = list(RefundAdjustment.objects.filter(commission_entry_id__in=entry_ids))
    refund_total = Decimal("0.00")
    for adjustment in refunds:
        reversal = JournalEntry.objects.filter(
            reference=f"AUTO-MARKETPLACE-REFUND-{adjustment.pk}", status=JournalEntry.Status.POSTED
        ).first()
        if not reversal:
            raise ValidationError("A seller refund adjustment has no posted reversal journal; finance review is required.")
        refund_total += adjustment.seller_net_reversal_amount

    prior_paid = SellerPayout.objects.select_for_update().filter(
        seller=payout.seller, currency=payout.currency, status=SellerPayout.Status.PAID
    ).exclude(pk=payout.pk)
    prior_paid_total = Decimal("0.00")
    for previous_payout in prior_paid:
        prior_journal = JournalEntry.objects.filter(
            reference=f"AUTO-SELLER-PAYOUT-{previous_payout.pk}", status=JournalEntry.Status.POSTED
        ).first()
        if not prior_journal:
            raise ValidationError("A previously paid seller payout has no posted journal; finance review is required.")
        prior_paid_total += previous_payout.amount

    liability_total = sum((entry.seller_net_amount for entry in entries), Decimal("0.00"))
    available_liability = liability_total - refund_total - prior_paid_total
    if payout.amount > available_liability:
        raise ValidationError("Payout exceeds the reconciled posted seller liability.")

    journal = JournalEntry.objects.create(
        reference=reference, entry_date=payout.settled_at.date(),
        description=f"Seller payout #{payout.pk} settlement",
        currency=payout.currency, created_by=actor,
    )
    JournalLine.objects.bulk_create([
        JournalLine(journal=journal, account=mapping.seller_payable_account,
                    debit=payout.amount, credit=Decimal("0.00"),
                    memo=f"Reduce seller payable for payout #{payout.pk}"),
        JournalLine(journal=journal, account=mapping.clearing_asset_account,
                    debit=Decimal("0.00"), credit=payout.amount,
                    memo=f"Record evidenced payout settlement #{payout.pk}"),
    ])
    return post_journal_entry(journal.pk, actor)



@transaction.atomic
def review_seller_payout(payout_id, actor, decision, note=""):
    """Move a pending seller payout into processing or cancel it with an audit trail."""
    from sellers.models import SellerPayout, SellerPayoutEvent

    payout = SellerPayout.objects.select_for_update().select_related("seller", "seller__payout_destination").get(pk=payout_id)
    destination = getattr(payout.seller, "payout_destination", None)
    if (
        destination is None
        or destination.status != destination.Status.VERIFIED
        or destination.method != payout.payout_method
        or destination.masked_destination != payout.destination_reference
        or not payout.destination_verified_at
        or destination.verified_at != payout.destination_verified_at
    ):
        raise ValidationError("Seller payout destination is missing, unverified, re-verified or has changed; cancel and request again after Finance review.")
    if payout.status != SellerPayout.Status.PENDING:
        raise ValidationError("Only pending seller payouts can be reviewed.")
    if payout.seller.user_id == actor.pk:
        raise ValidationError("A seller cannot review their own payout request.")
    if not isinstance(decision, str) or not isinstance(note, str):
        raise ValidationError("Seller payout decision and note must be plain text.")
    decision = decision.strip().lower()
    note = note.strip()
    if decision not in {"approve", "cancel"}:
        raise ValidationError("Decision must be approve or cancel.")
    if decision == "cancel" and len(note) < 5:
        raise ValidationError("A cancellation reason of at least five characters is required.")

    previous_status = payout.status
    payout.status = (
        SellerPayout.Status.PROCESSING
        if decision == "approve" else SellerPayout.Status.CANCELLED
    )
    payout.reviewed_by = actor
    payout.reviewed_at = timezone.now()
    if decision == "cancel":
        payout.rejection_reason = note
    payout.save(update_fields=[
        "status", "reviewed_by", "reviewed_at", "rejection_reason", "paid_at",
    ])
    SellerPayoutEvent.objects.create(
        payout=payout,
        event_type=SellerPayoutEvent.EventType.STATUS_CHANGED,
        previous_status=previous_status,
        new_status=payout.status,
        actor=actor,
        note=note[:500],
    )
    FinanceAuditEvent.objects.create(
        entity_type="seller_payout", object_id=payout.pk,
        action="approved_for_processing" if decision == "approve" else "cancelled",
        actor=actor, note=note,
        metadata={"amount": str(payout.amount), "currency": payout.currency},
    )
    return payout


@transaction.atomic
def settle_seller_payout_with_evidence(
    payout_id, actor, provider_reference, evidence_reference,
    refund_reconciliation_reference,
):
    """Record an evidenced external payment and post its seller-liability journal atomically."""
    from sellers.models import SellerPayout, SellerPayoutEvent

    payout = SellerPayout.objects.select_for_update().select_related("seller", "seller__payout_destination").get(pk=payout_id)
    destination = getattr(payout.seller, "payout_destination", None)
    if (
        destination is None
        or destination.status != destination.Status.VERIFIED
        or destination.method != payout.payout_method
        or destination.masked_destination != payout.destination_reference
        or not payout.destination_verified_at
        or destination.verified_at != payout.destination_verified_at
    ):
        raise ValidationError("The seller payout destination is no longer verified or its verification has changed since this payout was requested.")
    if any(not isinstance(value, str) for value in (
        provider_reference, evidence_reference, refund_reconciliation_reference,
    )):
        raise ValidationError(
            "Provider reference, settlement evidence and refund-reconciliation reference must be plain text."
        )
    provider_reference = provider_reference.strip()
    evidence_reference = evidence_reference.strip()
    refund_reconciliation_reference = refund_reconciliation_reference.strip()
    if any(len(value) > 180 for value in (
        provider_reference, evidence_reference, refund_reconciliation_reference,
    )):
        raise ValidationError("Seller payout references must not exceed 180 characters.")
    if any(any(ord(character) < 32 or ord(character) == 127 for character in value)
           for value in (provider_reference, evidence_reference, refund_reconciliation_reference)):
        raise ValidationError("Seller payout references cannot contain control characters.")
    if payout.status != SellerPayout.Status.PROCESSING:
        raise ValidationError("Only processing seller payouts can be settled.")
    if payout.reviewed_by_id == actor.pk:
        raise ValidationError("The payout reviewer cannot settle the same payout.")
    if not all((provider_reference, evidence_reference, refund_reconciliation_reference)):
        raise ValidationError(
            "Provider reference, settlement evidence and refund-reconciliation reference are required."
        )
    if SellerPayout.objects.filter(provider_reference=provider_reference).exclude(pk=payout.pk).exists():
        raise ValidationError("This provider reference has already been used for another payout.")

    previous_status = payout.status
    payout.status = SellerPayout.Status.PAID
    payout.provider_reference = provider_reference
    payout.settlement_evidence_reference = evidence_reference
    payout.refund_reconciliation_reference = refund_reconciliation_reference
    payout.settled_by = actor
    payout.settled_at = timezone.now()
    payout.save(update_fields=[
        "status", "provider_reference", "settlement_evidence_reference",
        "refund_reconciliation_reference", "settled_by", "settled_at", "paid_at",
    ])

    # This posts the existing seller-payable/clearing journal. Any failure rolls
    # back the payout status and evidence update with this outer transaction.
    settle_seller_payout(payout.pk, actor)

    SellerPayoutEvent.objects.create(
        payout=payout,
        event_type=SellerPayoutEvent.EventType.STATUS_CHANGED,
        previous_status=previous_status,
        new_status=payout.status,
        actor=actor,
        note="Provider-confirmed seller payout recorded with reconciliation evidence.",
    )
    FinanceAuditEvent.objects.create(
        entity_type="seller_payout", object_id=payout.pk,
        action="provider_payment_confirmed", actor=actor,
        note="External payout evidence recorded and seller liability journal posted.",
        metadata={
            "amount": str(payout.amount), "currency": payout.currency,
            "provider_reference": provider_reference,
            "evidence_reference": evidence_reference,
            "refund_reconciliation_reference": refund_reconciliation_reference,
        },
    )
    return payout

@transaction.atomic
def post_marketplace_delivery_fee_entry(order, actor):
    """Recognise centrally collected delivery fees once payment is verified.

    The function is idempotent per order. If Finance has not configured its
    posting map, it raises ValidationError so the caller can record a pending
    finance exception without reversing the provider-confirmed payment.
    """
    from .models import DeliveryFeePostingMap

    locked_order = order.__class__.objects.select_for_update().get(pk=order.pk)
    legs = list(locked_order.delivery_legs.select_related("seller").order_by("pk"))
    if not legs:
        return None
    currencies = {leg.currency for leg in legs}
    if len(currencies) != 1 or next(iter(currencies)) != locked_order.currency:
        raise ValidationError("Delivery fee legs do not reconcile to the order currency.")
    amount = sum((leg.fee for leg in legs), Decimal("0.00")).quantize(Decimal("0.01"))
    if amount <= 0:
        return None

    reference = f"AUTO-DELIVERY-FEE-ORDER-{locked_order.pk}"
    existing = JournalEntry.objects.filter(reference=reference).first()
    if existing:
        if existing.status != JournalEntry.Status.POSTED:
            raise ValidationError("A delivery fee journal exists but is not posted; Finance review is required.")
        return existing

    mapping = DeliveryFeePostingMap.objects.select_for_update().select_related(
        "clearing_asset_account", "delivery_income_account"
    ).filter(is_active=True).first()
    if mapping is None:
        raise ValidationError("No active ETG delivery fee posting map is configured.")
    if not mapping.clearing_asset_account.is_active or not mapping.delivery_income_account.is_active:
        raise ValidationError("Delivery fee posting accounts must remain active.")

    journal = JournalEntry.objects.create(
        reference=reference,
        entry_date=timezone.localdate(),
        description=f"Central delivery fees for Enock Shopping order #{locked_order.pk}",
        currency=locked_order.currency,
        created_by=actor,
    )
    JournalLine.objects.bulk_create([
        JournalLine(
            journal=journal, account=mapping.clearing_asset_account,
            debit=amount, credit=Decimal("0.00"),
            memo=f"Delivery fees collected centrally for order #{locked_order.pk}",
        ),
        JournalLine(
            journal=journal, account=mapping.delivery_income_account,
            debit=Decimal("0.00"), credit=amount,
            memo=f"Delivery income for order #{locked_order.pk}",
        ),
    ])
    return post_journal_entry(journal.pk, actor)



@transaction.atomic
def review_courier_earning(earning_id, actor, decision, note=""):
    """Approve a reconciled courier earning and recognise a separate courier payable."""
    from shipping.models import CourierEarning, CourierEarningEvent, CourierPayoutDestination
    from .models import CourierPayablePostingMap

    earning = CourierEarning.objects.select_for_update().select_related(
        "courier_user", "shipment", "rate"
    ).get(pk=earning_id)
    if earning.status != CourierEarning.Status.PENDING_REVIEW:
        raise ValidationError("Only courier earnings awaiting Finance review can be reviewed.")
    if earning.courier_user_id == actor.pk:
        raise ValidationError("A courier cannot approve their own earning.")
    if earning.events.filter(actor=actor, action__startswith="created").exists():
        raise ValidationError("The delivery-recording actor cannot approve the same courier earning.")
    if earning.rate_id and actor.pk in {
        earning.rate.created_by_id, earning.rate.approved_by_id,
    }:
        raise ValidationError("The courier rate creator or rate approver cannot approve this earning.")
    if not isinstance(decision, str) or not isinstance(note, str):
        raise ValidationError("Courier earning decision and note must be plain text.")
    decision = decision.strip().lower()
    note = note.strip()
    if decision not in {"approve", "reject"}:
        raise ValidationError("Decision must be approve or reject.")
    if decision == "reject":
        if not note:
            raise ValidationError("A reason is required when rejecting a courier earning.")
        updated = CourierEarning.objects.filter(
            pk=earning.pk, status=earning.Status.PENDING_REVIEW
        ).update(status=earning.Status.CANCELLED, hold_reason=note[:240])
        if updated != 1:
            raise ValidationError("This courier earning has already been reviewed; refresh the register.")
        CourierEarningEvent.objects.create(
            earning=earning, action="rejected", actor=actor, detail=note[:500],
        )
        FinanceAuditEvent.objects.create(
            entity_type="courier_earning", object_id=earning.pk, action="rejected",
            actor=actor, note=note[:500],
            metadata={"amount": str(earning.amount), "currency": earning.currency},
        )
        earning.status = CourierEarning.Status.CANCELLED
        earning.hold_reason = note[:240]
        return earning

    destination = CourierPayoutDestination.objects.select_for_update().filter(
        user_id=earning.courier_user_id,
        status=CourierPayoutDestination.Status.VERIFIED,
    ).first()
    if destination is None:
        raise ValidationError("Courier must have a Finance-verified payout destination before approval.")
    if earning.shipment.status != earning.shipment.Status.DELIVERED:
        raise ValidationError("Shipment must remain DELIVERED before courier earning approval.")
    if not earning.delivery_proof_id or not earning.payment_reference or not earning.rate_id:
        raise ValidationError("Delivery proof, reconciled payment and approved rate snapshots are required.")
    mapping = CourierPayablePostingMap.objects.select_for_update().select_related(
        "courier_expense_account", "courier_payable_account", "clearing_asset_account"
    ).filter(is_active=True).first()
    if mapping is None:
        raise ValidationError("Configure an active courier expense/payable/clearing map before approval.")
    if any(not account.is_active for account in (
        mapping.courier_expense_account, mapping.courier_payable_account,
        mapping.clearing_asset_account,
    )):
        raise ValidationError("All courier posting accounts must remain active.")

    reference = f"AUTO-COURIER-EARNING-{earning.pk}-ACCRUAL"
    journal = JournalEntry.objects.select_for_update().filter(reference=reference).first()
    if journal is None:
        journal = JournalEntry.objects.create(
            reference=reference, entry_date=timezone.localdate(),
            description=f"Courier earning accrual #{earning.pk}",
            currency=earning.currency, created_by=actor,
        )
        JournalLine.objects.bulk_create([
            JournalLine(
                journal=journal, account=mapping.courier_expense_account,
                debit=earning.amount, credit=Decimal("0.00"),
                memo=f"Recognise courier delivery expense #{earning.pk}",
            ),
            JournalLine(
                journal=journal, account=mapping.courier_payable_account,
                debit=Decimal("0.00"), credit=earning.amount,
                memo=f"Recognise courier payable #{earning.pk}",
            ),
        ])
    if journal.status != JournalEntry.Status.POSTED:
        post_journal_entry(journal.pk, actor)

    updated = CourierEarning.objects.filter(
        pk=earning.pk, status=CourierEarning.Status.PENDING_REVIEW
    ).update(status=CourierEarning.Status.APPROVED, hold_reason="")
    if updated != 1:
        raise ValidationError("This courier earning has already been reviewed; refresh the register.")
    CourierEarningEvent.objects.create(
        earning=earning, action="approved", actor=actor,
        detail=note[:500] or "Courier earning approved and courier payable recognised.",
        metadata={
            "amount": str(earning.amount), "currency": earning.currency,
            "journal_reference": reference,
            "destination_method": destination.method,
            "destination_provider": destination.provider_name,
            "destination_masked": destination.masked_destination,
            "destination_verified_at": destination.verified_at.isoformat() if destination.verified_at else "",
        },
    )
    FinanceAuditEvent.objects.create(
        entity_type="courier_earning", object_id=earning.pk, action="approved",
        actor=actor, note="Courier earning approved; separate courier payable journal posted.",
        metadata={
            "amount": str(earning.amount), "currency": earning.currency,
            "journal_reference": reference,
            "destination_method": destination.method,
            "destination_provider": destination.provider_name,
            "destination_masked": destination.masked_destination,
        },
    )
    earning.status = CourierEarning.Status.APPROVED
    earning.hold_reason = ""
    return earning


@transaction.atomic
def settle_courier_earning_with_evidence(
    earning_id, actor, provider_reference, evidence_reference,
    reconciliation_reference,
):
    """Record an externally completed courier payout against the courier payable."""
    from shipping.models import CourierEarning, CourierEarningEvent, CourierPayoutDestination
    from .models import CourierPayablePostingMap

    earning = CourierEarning.objects.select_for_update().select_related(
        "courier_user", "shipment"
    ).get(pk=earning_id)
    if earning.status != CourierEarning.Status.APPROVED:
        raise ValidationError("Only Finance-approved courier earnings can be settled.")
    if earning.courier_user_id == actor.pk:
        raise ValidationError("A courier cannot settle their own payout.")
    approval = earning.events.filter(action="approved").order_by("-created_at", "-pk").first()
    if approval is None or approval.actor_id == actor.pk:
        raise ValidationError("A different Finance supervisor must settle an approved courier earning.")
    destination = CourierPayoutDestination.objects.select_for_update().filter(
        user_id=earning.courier_user_id,
        status=CourierPayoutDestination.Status.VERIFIED,
    ).first()
    if destination is None:
        raise ValidationError("Courier payout destination is no longer Finance-verified.")
    snapshot = approval.metadata or {}
    if any((
        snapshot.get("destination_method") != destination.method,
        snapshot.get("destination_provider") != destination.provider_name,
        snapshot.get("destination_masked") != destination.masked_destination,
        snapshot.get("destination_verified_at") != (
            destination.verified_at.isoformat() if destination.verified_at else ""
        ),
    )):
        raise ValidationError("Courier payout destination verification changed after approval; a new review is required.")
    if any(not isinstance(value, str) for value in (
        provider_reference, evidence_reference, reconciliation_reference,
    )):
        raise ValidationError(
            "Provider reference, settlement evidence and reconciliation reference must be plain text."
        )
    provider_reference = provider_reference.strip()
    evidence_reference = evidence_reference.strip()
    reconciliation_reference = reconciliation_reference.strip()
    if any(len(value) > 180 for value in (
        provider_reference, evidence_reference, reconciliation_reference,
    )):
        raise ValidationError("Courier payout references must not exceed 180 characters.")
    if any(any(ord(character) < 32 or ord(character) == 127 for character in value)
           for value in (provider_reference, evidence_reference, reconciliation_reference)):
        raise ValidationError("Courier payout references cannot contain control characters.")
    if not all((provider_reference, evidence_reference, reconciliation_reference)):
        raise ValidationError("Provider reference, settlement evidence and reconciliation reference are required.")
    if earning.events.filter(metadata__provider_reference=provider_reference).exists():
        raise ValidationError("This provider reference has already been used for this courier earning.")
    from shipping.models import CourierEarningEvent as EarningEvent
    if EarningEvent.objects.filter(action="paid", metadata__provider_reference=provider_reference).exists():
        raise ValidationError("This provider reference has already been used for another courier payout.")

    mapping = CourierPayablePostingMap.objects.select_for_update().select_related(
        "courier_payable_account", "clearing_asset_account"
    ).filter(is_active=True).first()
    if mapping is None:
        raise ValidationError("No active courier payable/clearing posting map is configured.")
    if not mapping.courier_payable_account.is_active or not mapping.clearing_asset_account.is_active:
        raise ValidationError("Courier payable and clearing accounts must remain active.")

    reference = f"AUTO-COURIER-EARNING-{earning.pk}-SETTLEMENT"
    journal = JournalEntry.objects.select_for_update().filter(reference=reference).first()
    if journal is None:
        journal = JournalEntry.objects.create(
            reference=reference, entry_date=timezone.localdate(),
            description=f"Courier payout settlement #{earning.pk}",
            currency=earning.currency, created_by=actor,
        )
        JournalLine.objects.bulk_create([
            JournalLine(
                journal=journal, account=mapping.courier_payable_account,
                debit=earning.amount, credit=Decimal("0.00"),
                memo=f"Reduce courier payable #{earning.pk}",
            ),
            JournalLine(
                journal=journal, account=mapping.clearing_asset_account,
                debit=Decimal("0.00"), credit=earning.amount,
                memo=f"Record evidenced courier payout #{earning.pk}",
            ),
        ])
    if journal.status != JournalEntry.Status.POSTED:
        post_journal_entry(journal.pk, actor)

    updated = CourierEarning.objects.filter(
        pk=earning.pk, status=CourierEarning.Status.APPROVED
    ).update(status=CourierEarning.Status.PAID)
    if updated != 1:
        raise ValidationError("This courier earning is no longer awaiting settlement; refresh the register.")
    EarningEvent.objects.create(
        earning=earning, action="paid", actor=actor,
        detail="External courier payout recorded with provider and reconciliation evidence.",
        metadata={
            "amount": str(earning.amount), "currency": earning.currency,
            "provider_reference": provider_reference,
            "evidence_reference": evidence_reference,
            "reconciliation_reference": reconciliation_reference,
            "journal_reference": reference,
            "destination_method": destination.method,
            "destination_provider": destination.provider_name,
            "destination_masked": destination.masked_destination,
        },
    )
    FinanceAuditEvent.objects.create(
        entity_type="courier_earning", object_id=earning.pk, action="paid",
        actor=actor, note="External courier payout evidence recorded and payable liability cleared.",
        metadata={
            "amount": str(earning.amount), "currency": earning.currency,
            "provider_reference": provider_reference,
            "evidence_reference": evidence_reference,
            "reconciliation_reference": reconciliation_reference,
            "journal_reference": reference,
        },
    )
    earning.status = CourierEarning.Status.PAID
    return earning


@transaction.atomic
def resolve_courier_earning_hold(earning_id, actor, note=""):
    """Move a held earning to Finance review after verified payment and rate evidence.

    COD is eligible only when its Payment is linked to an approved CODReconciliation;
    a courier declaration or manually created payment is never sufficient.
    """
    from payments.models import Payment
    from shipping.models import CourierEarning, CourierEarningEvent, CourierEarningRate

    earning = CourierEarning.objects.select_for_update().select_related(
        "courier_user", "shipment__order", "delivery_proof"
    ).get(pk=earning_id)
    if earning.status != CourierEarning.Status.ON_HOLD:
        raise ValidationError("Only courier earnings currently on hold can be resolved.")
    if earning.courier_user_id == actor.pk:
        raise ValidationError("A courier cannot resolve their own earning hold.")
    if earning.events.filter(actor=actor, action__startswith="created").exists():
        raise ValidationError("The delivery-recording actor cannot resolve the same earning hold.")
    if not isinstance(note, str):
        raise ValidationError("Finance reconciliation note must be plain text.")
    note = note.strip()
    if not note:
        raise ValidationError("A Finance reconciliation note is required.")
    order = earning.shipment.order
    if earning.shipment.status != earning.shipment.Status.DELIVERED or not earning.delivery_proof_id:
        raise ValidationError("A delivered shipment and recorded delivery proof are required.")
    payment = Payment.objects.select_for_update().filter(order=order).first()
    if not payment or not (
        payment.status == Payment.Status.SUCCEEDED
        and payment.user_id == order.user_id
        and payment.provider == order.payment_method
        and payment.amount == order.total
        and payment.currency.upper() == order.currency.upper()
        and payment.reference.strip()
    ):
        raise ValidationError("A verified payment matching this order, amount and currency is required.")
    if order.payment_method == "cash_on_delivery":
        from payments.models import CODReconciliation
        if not CODReconciliation.objects.filter(
            payment=payment, status=CODReconciliation.Status.APPROVED
        ).exists():
            raise ValidationError("COD courier earnings require an approved central-deposit reconciliation linked to this payment.")
    delivered_on = earning.shipment.actual_delivery_date or timezone.localdate()
    rate = CourierEarningRate.objects.filter(
        transport_mode=earning.transport_mode,
        currency=order.currency.upper(),
        is_active=True,
        effective_from__lte=delivered_on,
    ).filter(
        Q(effective_until__isnull=True) | Q(effective_until__gte=delivered_on)
    ).order_by("-effective_from", "-pk").first()
    if rate is None or not rate.approved_by_id or not rate.approved_at:
        raise ValidationError("An active, independently approved courier rate for this transport mode and currency is required.")
    if actor.pk in {rate.created_by_id, rate.approved_by_id}:
        raise ValidationError("The courier rate creator or approver cannot resolve this earning hold.")
    updated = CourierEarning.objects.filter(
        pk=earning.pk, status=CourierEarning.Status.ON_HOLD
    ).update(
        rate=rate,
        currency=rate.currency,
        amount=rate.amount_per_delivery,
        payment_reference=payment.reference,
        payment_amount=payment.amount,
        status=CourierEarning.Status.PENDING_REVIEW,
        hold_reason="",
    )
    if updated != 1:
        raise ValidationError("This courier earning hold has already been resolved; refresh the register.")
    CourierEarningEvent.objects.create(
        earning=earning,
        action="hold_resolved",
        actor=actor,
        detail=note[:500],
        metadata={
            "payment_reference": payment.reference,
            "payment_amount": str(payment.amount),
            "payment_currency": payment.currency,
            "rate_id": rate.pk,
            "rate_amount": str(rate.amount_per_delivery),
            "rate_currency": rate.currency,
        },
    )
    FinanceAuditEvent.objects.create(
        entity_type="courier_earning",
        object_id=earning.pk,
        action="hold_resolved",
        actor=actor,
        note=note[:500],
        metadata={
            "payment_reference": payment.reference,
            "rate_id": rate.pk,
            "amount": str(rate.amount_per_delivery),
            "currency": rate.currency,
        },
    )
    earning.rate = rate
    earning.currency = rate.currency
    earning.amount = rate.amount_per_delivery
    earning.payment_reference = payment.reference
    earning.payment_amount = payment.amount
    earning.status = CourierEarning.Status.PENDING_REVIEW
    earning.hold_reason = ""
    return earning
