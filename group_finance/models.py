from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone


class BusinessDivision(models.Model):
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=160, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ExpenseCategory(models.Model):
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "expense categories"

    def __str__(self):
        return self.name


class Budget(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        CLOSED = "closed", "Closed"

    division = models.ForeignKey(BusinessDivision, on_delete=models.PROTECT, related_name="budgets")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, null=True, blank=True, related_name="budgets")
    period_start = models.DateField()
    period_end = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(max_length=3, default="UGX")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_etg_budgets")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="approved_etg_budgets")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_start", "division__name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(period_end__gte=models.F("period_start")), name="etg_budget_valid_period"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="etg_budget_positive_amount"),
        ]
        indexes = [models.Index(fields=["division", "status", "currency"], name="etg_budget_div_status_idx")]

    def __str__(self):
        return f"{self.division} — {self.amount} {self.currency}"


class Expense(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted for review"
        APPROVED = "approved", "Approved for payment"
        REJECTED = "rejected", "Rejected"
        PAID = "paid", "Paid"

    division = models.ForeignKey(BusinessDivision, on_delete=models.PROTECT, related_name="expenses")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    description = models.TextField()
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(max_length=3, default="UGX")
    expense_date = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="submitted_etg_expenses")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="reviewed_etg_expenses")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="paid_etg_expenses")
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_reference = models.CharField(max_length=180, blank=True)
    evidence_reference = models.CharField(max_length=180, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-expense_date", "-created_at"]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="etg_expense_positive_amount")]
        indexes = [
            models.Index(fields=["division", "status", "expense_date"], name="etg_exp_div_status_date_idx"),
            models.Index(fields=["currency", "status"], name="etg_exp_currency_status_idx"),
        ]

    def clean(self):
        if self.status == self.Status.PAID:
            if not self.payment_reference.strip() or not self.evidence_reference.strip():
                raise ValidationError("A paid expense requires payment and evidence references.")
            if not self.paid_by_id or not self.paid_at:
                raise ValidationError("A paid expense requires settlement audit details.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.division} — {self.amount} {self.currency}"


class FinanceAuditEvent(models.Model):
    entity_type = models.CharField(max_length=40)
    object_id = models.PositiveBigIntegerField()
    action = models.CharField(max_length=40)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="etg_finance_audit_events")
    note = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["entity_type", "object_id", "created_at"], name="etg_fin_audit_entity_idx")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Finance audit events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Finance audit events cannot be deleted.")

    def __str__(self):
        return f"{self.entity_type}:{self.object_id} {self.action}"


class IncomeRecord(models.Model):
    class Status(models.TextChoices):
        RECORDED = "recorded", "Recorded — awaiting verification"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    division = models.ForeignKey(BusinessDivision, on_delete=models.PROTECT, related_name="income_records")
    description = models.CharField(max_length=240)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(max_length=3, default="UGX")
    income_date = models.DateField()
    source_reference = models.CharField(max_length=180)
    evidence_reference = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RECORDED)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_etg_income")
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="verified_etg_income")
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-income_date", "-created_at"]
        indexes = [models.Index(fields=["division", "status", "currency", "income_date"], name="etg_income_div_status_idx")]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="etg_income_positive_amount")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Income records are immutable; use the verification workflow.")
        if self.status != self.Status.RECORDED:
            raise ValidationError("New income records must begin in recorded status.")
        if not self.division.is_active:
            raise ValidationError("Income must be recorded against an active division.")
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValidationError("Use a three-letter currency code.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Income records cannot be deleted.")

    def __str__(self):
        return f"{self.division} — {self.amount} {self.currency}"


class AssetRecord(models.Model):
    """Immutable acquisition record for an ETG-owned physical or digital asset."""
    class Condition(models.TextChoices):
        NEW = "new", "New"
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        POOR = "poor", "Poor"
        DAMAGED = "damaged", "Damaged"

    division = models.ForeignKey(BusinessDivision, on_delete=models.PROTECT, related_name="assets")
    asset_tag = models.CharField(max_length=64, unique=True)
    asset_type = models.CharField(max_length=100)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    manufacturer = models.CharField(max_length=120, blank=True)
    model_number = models.CharField(max_length=120, blank=True)
    serial_number = models.CharField(max_length=160, blank=True)
    acquired_on = models.DateField()
    acquisition_cost = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))])
    currency = models.CharField(max_length=3, default="UGX")
    condition = models.CharField(max_length=12, choices=Condition.choices, default=Condition.GOOD)
    location = models.CharField(max_length=180, blank=True)
    custodian_name = models.CharField(max_length=160, blank=True)
    source_reference = models.CharField(max_length=180)
    evidence_reference = models.CharField(max_length=180)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_etg_assets")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["division__name", "asset_tag"]
        indexes = [
            models.Index(fields=["division", "condition"], name="etg_asset_div_cond_idx"),
            models.Index(fields=["asset_type", "acquired_on"], name="etg_asset_type_date_idx"),
        ]
        constraints = [models.CheckConstraint(condition=models.Q(acquisition_cost__gte=0), name="etg_asset_nonnegative_cost")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Asset acquisition records are immutable.")
        if not self.division.is_active:
            raise ValidationError("Assets must be assigned to an active division.")
        self.asset_tag = (self.asset_tag or "").strip().upper()
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValidationError("Use a three-letter currency code.")
        if not self.source_reference.strip() or not self.evidence_reference.strip():
            raise ValidationError("Source and evidence references are required.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Asset acquisition records cannot be deleted.")

    def __str__(self):
        return f"{self.asset_tag} — {self.name}"

class AssetEvent(models.Model):
    """Append-only proposed lifecycle event for a registered ETG asset."""
    class EventType(models.TextChoices):
        CUSTODY_TRANSFER = "custody_transfer", "Custody transfer"
        MAINTENANCE = "maintenance", "Maintenance"
        CONDITION_REVIEW = "condition_review", "Condition review"
        DISPOSAL_REQUEST = "disposal_request", "Disposal request"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending independent review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    asset = models.ForeignKey(AssetRecord, on_delete=models.PROTECT, related_name="events")
    event_type = models.CharField(max_length=24, choices=EventType.choices)
    event_date = models.DateField()
    description = models.TextField()
    previous_custodian = models.CharField(max_length=160, blank=True)
    new_custodian = models.CharField(max_length=160, blank=True)
    previous_location = models.CharField(max_length=180, blank=True)
    new_location = models.CharField(max_length=180, blank=True)
    condition = models.CharField(max_length=12, choices=AssetRecord.Condition.choices, blank=True)
    service_provider = models.CharField(max_length=180, blank=True)
    cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True,
                               validators=[MinValueValidator(Decimal("0.00"))])
    currency = models.CharField(max_length=3, default="UGX")
    source_reference = models.CharField(max_length=180)
    evidence_reference = models.CharField(max_length=180)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="submitted_etg_asset_events")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="reviewed_etg_asset_events")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-event_date", "-created_at"]
        indexes = [
            models.Index(fields=["asset", "event_type", "event_date"], name="etg_asset_event_type_idx"),
            models.Index(fields=["status", "event_date"], name="etg_asset_event_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(cost__isnull=True) | models.Q(cost__gte=0),
                                   name="etg_asset_event_nonnegative_cost"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Asset lifecycle events are immutable; use the review workflow.")
        if self.status != self.Status.PENDING:
            raise ValidationError("New asset events must begin pending review.")
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValidationError("Use a three-letter currency code.")
        if not self.source_reference.strip() or not self.evidence_reference.strip():
            raise ValidationError("Source and evidence references are required.")
        if self.event_type == self.EventType.CUSTODY_TRANSFER and not (self.new_custodian.strip() and self.new_location.strip()):
            raise ValidationError("A custody transfer requires the new custodian and location.")
        if self.event_type == self.EventType.MAINTENANCE and not self.service_provider.strip():
            raise ValidationError("A maintenance event requires a service provider.")
        if self.event_type == self.EventType.CONDITION_REVIEW and not self.condition:
            raise ValidationError("A condition review requires the assessed condition.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Asset lifecycle events cannot be deleted.")

    def __str__(self):
        return f"{self.asset.asset_tag} — {self.get_event_type_display()} ({self.status})"


class LedgerAccount(models.Model):
    class AccountType(models.TextChoices):
        ASSET = "asset", "Asset"
        LIABILITY = "liability", "Liability"
        EQUITY = "equity", "Equity"
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    class NormalBalance(models.TextChoices):
        DEBIT = "debit", "Debit"
        CREDIT = "credit", "Credit"

    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=140)
    account_type = models.CharField(max_length=12, choices=AccountType.choices)
    normal_balance = models.CharField(max_length=6, choices=NormalBalance.choices)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]
    def clean(self):
        if not self.code or not self.code[0].isalnum() or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in self.code):
            raise ValidationError("Account code must use uppercase letters, numbers, dots, underscores or hyphens.")
        expected = (
            self.NormalBalance.DEBIT
            if self.account_type in {self.AccountType.ASSET, self.AccountType.EXPENSE}
            else self.NormalBalance.CREDIT
        )
        if self.normal_balance != expected:
            raise ValidationError("Normal balance must match the account type.")

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.is_system or self.journal_lines.exists():
            raise ValidationError("System or used ledger accounts cannot be deleted.")
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.code} — {self.name}"


class JournalEntry(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"

    reference = models.CharField(max_length=64, unique=True)
    entry_date = models.DateField()
    description = models.CharField(max_length=240)
    currency = models.CharField(max_length=3, default="UGX")
    is_closing_entry = models.BooleanField(default=False)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_etg_journals")
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="posted_etg_journals")
    posted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-entry_date", "-created_at"]
        indexes = [models.Index(fields=["status", "entry_date"], name="etg_journal_status_date_idx")]

    def clean(self):
        self.reference = (self.reference or "").strip().upper()
        self.description = (self.description or "").strip()
        self.currency = (self.currency or "").strip().upper()
        if not self.reference or any(ord(character) < 32 or ord(character) == 127 for character in self.reference):
            raise ValidationError({"reference": "Journal reference must be non-empty and contain no control characters."})
        if not self.description or any(ord(character) < 32 or ord(character) == 127 for character in self.description):
            raise ValidationError({"description": "Journal description must be non-empty and contain no control characters."})
        if len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValidationError({"currency": "Use a three-letter ASCII currency code."})
        period = AccountingPeriod.objects.filter(
            start_date__lte=self.entry_date, end_date__gte=self.entry_date,
        ).first()
        if period and period.status == AccountingPeriod.Status.CLOSED:
            raise ValidationError(f"Accounting period {period.code} is closed; new draft journals are not allowed.")
        if self.status == self.Status.POSTED and (not self.posted_by_id or not self.posted_at):
            raise ValidationError("Posted journals require posting actor and timestamp.")

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.pk:
            previous = JournalEntry.objects.get(pk=self.pk)
            if previous.status == self.Status.POSTED:
                raise ValidationError("Posted journal entries are immutable.")
        # Serialize draft creation/date changes with period closure. The close
        # service locks this same period row before checking for draft journals.
        AccountingPeriod.objects.select_for_update().filter(
            start_date__lte=self.entry_date, end_date__gte=self.entry_date,
        ).first()
        self.reference = (self.reference or "").strip().upper()
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status == self.Status.POSTED:
            raise ValidationError("Posted journal entries cannot be deleted.")
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.reference} — {self.currency}"


class JournalLine(models.Model):
    journal = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="journal_lines")
    debit = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    credit = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    memo = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(debit__gte=0), name="etg_journal_line_debit_nonnegative"),
            models.CheckConstraint(condition=models.Q(credit__gte=0), name="etg_journal_line_credit_nonnegative"),
            models.CheckConstraint(
                condition=(models.Q(debit__gt=0, credit=0) | models.Q(credit__gt=0, debit=0)),
                name="etg_journal_line_one_sided_positive",
            ),
        ]

    def clean(self):
        if self.journal_id and self.journal.status == JournalEntry.Status.POSTED:
            raise ValidationError("Lines cannot be changed after a journal is posted.")
        if self.account_id and not self.account.is_active:
            raise ValidationError("Select an active ledger account.")

    def save(self, *args, **kwargs):
        if self.pk and JournalLine.objects.filter(pk=self.pk, journal__status=JournalEntry.Status.POSTED).exists():
            raise ValidationError("Posted journal lines are immutable.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.journal.status == JournalEntry.Status.POSTED:
            raise ValidationError("Posted journal lines cannot be deleted.")
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.journal.reference} — {self.account.code}"


class LedgerPostingMap(models.Model):
    class SourceType(models.TextChoices):
        VERIFIED_INCOME = "verified_income", "Verified income"
        PAID_EXPENSE = "paid_expense", "Paid expense"

    source_type = models.CharField(max_length=24, choices=SourceType.choices, unique=True)
    debit_account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="debit_posting_maps")
    credit_account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="credit_posting_maps")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["source_type"]

    def clean(self):
        if not self.debit_account_id or not self.credit_account_id:
            return
        if self.debit_account_id == self.credit_account_id:
            raise ValidationError("Debit and credit accounts must be different.")
        if not self.debit_account.is_active or not self.credit_account.is_active:
            raise ValidationError("Posting maps require active ledger accounts.")
        expected = {
            self.SourceType.VERIFIED_INCOME: ("asset", "income"),
            self.SourceType.PAID_EXPENSE: ("expense", "asset"),
        }.get(self.source_type)
        if expected and (self.debit_account.account_type, self.credit_account.account_type) != expected:
            raise ValidationError("The selected account types do not match this source posting rule.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_source_type_display()}: {self.debit_account.code} / {self.credit_account.code}"


class MarketplaceCommissionPostingMap(models.Model):
    """Account mapping for gross marketplace proceeds and seller liabilities."""
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["is_active"], condition=models.Q(is_active=True), name="etg_one_active_marketplace_map"),
        ]

    clearing_asset_account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="marketplace_clearing_maps")
    commission_income_account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="marketplace_income_maps")
    seller_payable_account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="marketplace_seller_payable_maps")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        accounts = [self.clearing_asset_account, self.commission_income_account, self.seller_payable_account]
        if any(account is None for account in accounts):
            return
        if len({account.pk for account in accounts}) != 3:
            raise ValidationError("Marketplace clearing, commission income and seller payable accounts must be different.")
        if any(not account.is_active for account in accounts):
            raise ValidationError("Marketplace posting maps require active accounts.")
        if [account.account_type for account in accounts] != ["asset", "income", "liability"]:
            raise ValidationError("Marketplace posting accounts must be asset, income and liability respectively.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return "Marketplace commission and seller liability posting map"


class AccountingPeriod(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=120)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)
    retained_earnings_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT, null=True, blank=True,
        related_name="accounting_period_closures",
    )
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="closed_etg_accounting_periods",
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_etg_accounting_periods",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date", "code"]
        constraints = [
            models.CheckConstraint(condition=models.Q(end_date__gte=models.F("start_date")), name="etg_period_valid_dates"),
        ]
        indexes = [models.Index(fields=["status", "start_date", "end_date"], name="etg_period_status_dates_idx")]

    def clean(self):
        if not self.code or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in self.code):
            raise ValidationError("Period code must use uppercase letters, numbers, underscores or hyphens.")
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError("Accounting period end date must not precede its start date.")
        if self.start_date and self.end_date:
            overlaps = AccountingPeriod.objects.filter(
                start_date__lte=self.end_date, end_date__gte=self.start_date,
            ).exclude(pk=self.pk)
            if overlaps.exists():
                raise ValidationError("Accounting periods cannot overlap.")
        if self.status == self.Status.CLOSED and (not self.closed_by_id or not self.closed_at):
            raise ValidationError("Closed periods require a closing actor and timestamp.")
        if self.retained_earnings_account_id and self.retained_earnings_account.account_type != LedgerAccount.AccountType.EQUITY:
            raise ValidationError("Retained earnings must map to an equity account.")

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        if self.pk:
            previous = AccountingPeriod.objects.get(pk=self.pk)
            if previous.status == self.Status.CLOSED:
                raise ValidationError("Closed accounting periods are immutable.")
            if any(getattr(previous, field) != getattr(self, field) for field in ("code", "name", "start_date", "end_date", "created_by_id")):
                raise ValidationError("Accounting period definitions cannot be edited after creation.")
            if self.status == self.Status.CLOSED and not getattr(self, "_closing_via_service", False):
                raise ValidationError("Use the controlled accounting period close service.")
        self.__dict__.pop("_closing_via_service", None)
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status == self.Status.CLOSED or self.closed_at:
            raise ValidationError("Closed accounting periods cannot be deleted.")
        if JournalEntry.objects.filter(entry_date__gte=self.start_date, entry_date__lte=self.end_date).exists():
            raise ValidationError("Accounting periods containing journal activity cannot be deleted.")
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.code} — {self.name}"


class EmployeePaymentProfile(models.Model):
    """Staff-owned payout destination metadata; never store PINs or full account numbers."""

    class Method(models.TextChoices):
        MTN_MOMO = "mtn_momo", "MTN Mobile Money"
        AIRTEL_MONEY = "airtel_money", "Airtel Money"
        BANK = "bank", "Bank transfer"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="etg_payment_profile",
    )
    method = models.CharField(max_length=20, choices=Method.choices)
    masked_destination = models.CharField(
        max_length=80,
        help_text="Masked display only, e.g. +256 7XX XXX 123 or bank ••••1234.",
    )
    provider_recipient_reference = models.CharField(
        max_length=180, blank=True,
        help_text="Opaque recipient ID returned by a verified payout provider; never a PIN or account secret.",
    )
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="verified_etg_payment_profiles",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider_recipient_reference"],
                condition=models.Q(is_verified=True) & ~models.Q(provider_recipient_reference=""),
                name="etg_verified_recipient_ref_unique",
            ),
        ]

    def clean(self):
        import re
        if self.user_id and (not self.user.is_staff or not self.user.is_active or self.user.is_superuser):
            raise ValidationError("Only an active ETG staff account can have a payroll payment profile.")
        digits = re.sub(r"\D", "", self.masked_destination or "")
        if len(digits) > 8:
            raise ValidationError("Store only a masked destination, never a full phone or bank account number.")
        if self.is_verified and not (
            self.verified_by_id and self.verified_at and self.provider_recipient_reference.strip()
        ):
            raise ValidationError("A verified payment profile requires a provider recipient reference and verification audit.")
        if self.verified_by_id == self.user_id and self.verified_by_id:
            raise ValidationError("Employees cannot verify their own payroll destination.")
        if self.verified_by_id and (
            not self.verified_by.is_active
            or not self.verified_by.is_staff
            or self.verified_by.is_superuser
        ):
            raise ValidationError("Only an active ETG staff member can verify a payroll destination.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user} — {self.method} — {self.masked_destination}"


class StaffCompensation(models.Model):
    """Approved salary terms linked to one ETG staff account."""

    class Frequency(models.TextChoices):
        MONTHLY = "monthly", "Monthly"

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="etg_compensation",
    )
    base_salary = models.DecimalField(
        max_digits=14, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    currency = models.CharField(max_length=3, default="UGX")
    frequency = models.CharField(max_length=12, choices=Frequency.choices, default=Frequency.MONTHLY)
    effective_from = models.DateField()
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_etg_compensation",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="approved_etg_compensation",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["employee"], condition=models.Q(is_active=True),
                name="etg_one_active_compensation_per_staff",
            ),
        ]

    def clean(self):
        if self.employee_id and (not self.employee.is_staff or self.employee.is_superuser):
            raise ValidationError("Compensation can only be assigned to a non-owner ETG staff account.")
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValidationError("Use an uppercase three-letter salary currency.")
        if self.approved_by_id:
            if self.approved_by_id == self.created_by_id:
                raise ValidationError("The compensation creator cannot approve their own salary terms.")
            if not self.approved_at:
                raise ValidationError("Approved compensation requires an approval timestamp.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.employee} — {self.base_salary} {self.currency}/{self.frequency}"


class PayrollRun(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        PROCESSING = "processing", "Processing"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    period_start = models.DateField()
    period_end = models.DateField()
    pay_date = models.DateField()
    currency = models.CharField(max_length=3, default="UGX")
    total_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_etg_payroll_runs",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="approved_etg_payroll_runs",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_start", "-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(period_end__gte=models.F("period_start")), name="etg_payroll_valid_period"),
            models.CheckConstraint(condition=models.Q(total_amount__gte=0), name="etg_payroll_total_nonnegative"),
            models.UniqueConstraint(fields=["period_start", "period_end", "currency"], name="etg_payroll_period_currency_unique"),
        ]

    def clean(self):
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValidationError("Use an uppercase three-letter payroll currency.")
        if self.status == self.Status.APPROVED and (not self.approved_by_id or not self.approved_at):
            raise ValidationError("Approved payroll runs require approval audit details.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Payroll {self.period_start} to {self.period_end} — {self.status}"


class PayrollLine(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting payment"
        PAID = "paid", "Paid"

    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="lines")
    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="etg_payroll_lines",
    )
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    deductions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="UGX")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    payment_reference = models.CharField(max_length=180, blank=True)
    evidence_reference = models.CharField(max_length=180, blank=True)
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="settled_etg_payroll_lines",
    )
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["employee__username"]
        constraints = [
            models.UniqueConstraint(fields=["run", "employee"], name="etg_payroll_one_line_per_staff"),
            models.CheckConstraint(condition=models.Q(gross_amount__gt=0), name="etg_payroll_gross_positive"),
            models.CheckConstraint(condition=models.Q(deductions__gte=0), name="etg_payroll_deductions_nonnegative"),
            models.CheckConstraint(condition=models.Q(net_amount__gte=0), name="etg_payroll_net_nonnegative"),
            models.UniqueConstraint(
                fields=["payment_reference"],
                condition=~models.Q(payment_reference=""),
                name="etg_payroll_payment_ref_unique",
            ),
        ]

    def clean(self):
        if self.employee_id and (
            not self.employee.is_staff or self.employee.is_superuser
            or (self._state.adding and not self.employee.is_active)
        ):
            raise ValidationError("New payroll lines can only be created for active ETG staff.")
        if self.net_amount != self.gross_amount - self.deductions:
            raise ValidationError("Net salary must equal gross salary less deductions.")
        if self.run_id and self.currency != self.run.currency:
            raise ValidationError("Payroll line currency must match its payroll run.")
        if self.status == self.Status.PAID and not all((
            self.payment_reference.strip(), self.evidence_reference.strip(),
            self.paid_by_id, self.paid_at,
        )):
            raise ValidationError("Paid payroll lines require payment reference, evidence and settlement audit details.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.employee} — {self.net_amount} {self.currency}"


class PayrollEvent(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    note = models.CharField(max_length=1000, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Payroll events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Payroll events cannot be deleted.")

    def __str__(self):
        return f"Payroll #{self.run_id}: {self.action}"

class DeliveryFeePostingMap(models.Model):
    """ETG ledger accounts for delivery fees collected with marketplace orders."""

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"],
                condition=models.Q(is_active=True),
                name="etg_one_active_delivery_fee_map",
            ),
        ]

    clearing_asset_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT,
        related_name="delivery_fee_clearing_maps",
    )
    delivery_income_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT,
        related_name="delivery_fee_income_maps",
    )
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        accounts = [self.clearing_asset_account, self.delivery_income_account]
        if any(account is None for account in accounts):
            return
        if self.clearing_asset_account_id == self.delivery_income_account_id:
            raise ValidationError("Delivery clearing and income accounts must be different.")
        if any(not account.is_active for account in accounts):
            raise ValidationError("Delivery fee posting maps require active accounts.")
        if self.clearing_asset_account.account_type != LedgerAccount.AccountType.ASSET:
            raise ValidationError("The delivery clearing account must be an asset account.")
        if self.delivery_income_account.account_type != LedgerAccount.AccountType.INCOME:
            raise ValidationError("The delivery income account must be an income account.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return "Delivery fee clearing and income posting map"



class CourierPayablePostingMap(models.Model):
    """Separate expense, courier liability and clearing accounts for courier earnings."""

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"], condition=models.Q(is_active=True),
                name="etg_one_active_courier_map",
            ),
        ]

    courier_expense_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT,
        related_name="courier_expense_maps",
    )
    courier_payable_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT,
        related_name="courier_payable_maps",
    )
    clearing_asset_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT,
        related_name="courier_clearing_maps",
    )
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        accounts = [
            self.courier_expense_account,
            self.courier_payable_account,
            self.clearing_asset_account,
        ]
        if any(account is None for account in accounts):
            return
        if len({account.pk for account in accounts}) != 3:
            raise ValidationError("Courier expense, payable and clearing accounts must be different.")
        if any(not account.is_active for account in accounts):
            raise ValidationError("Courier posting maps require active accounts.")
        expected = [
            LedgerAccount.AccountType.EXPENSE,
            LedgerAccount.AccountType.LIABILITY,
            LedgerAccount.AccountType.ASSET,
        ]
        if [account.account_type for account in accounts] != expected:
            raise ValidationError("Courier posting accounts must be expense, liability and asset respectively.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return "Courier expense, payable and clearing posting map"



class DisbursementInstruction(models.Model):
    """Provider-neutral, maker-checker instruction; never stores raw destination data."""

    class SourceKind(models.TextChoices):
        SELLER_PAYOUT = "seller_payout", "Seller payout"
        COURIER_EARNING = "courier_earning", "Courier earning"
        PAYROLL_LINE = "payroll_line", "Payroll line"

    class Status(models.TextChoices):
        AWAITING_APPROVAL = "awaiting_approval", "Awaiting independent approval"
        APPROVED = "approved", "Approved; not yet submitted"
        SUBMITTED = "submitted", "Submitted to provider"
        UNKNOWN = "unknown", "Provider outcome unknown; retries frozen"
        SUCCEEDED = "succeeded", "Provider-confirmed success"
        FAILED = "failed", "Provider-confirmed failure"
        CANCELLED = "cancelled", "Cancelled before submission"

    source_kind = models.CharField(max_length=24, choices=SourceKind.choices)
    source_id = models.PositiveBigIntegerField()
    source_reference = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(max_length=3)
    provider = models.CharField(max_length=32)
    recipient_reference = models.CharField(max_length=180)
    recipient_masked = models.CharField(max_length=80)
    recipient_verified_at = models.DateTimeField()
    idempotency_key = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AWAITING_APPROVAL, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_disbursement_instructions")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="approved_disbursement_instructions")
    approved_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="submitted_disbursement_instructions")
    submitted_at = models.DateTimeField(null=True, blank=True)
    provider_transaction_reference = models.CharField(max_length=180, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["source_kind", "source_id"], name="etg_disb_source_once"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="etg_disb_amount_positive"),
            models.CheckConstraint(condition=models.Q(currency__regex=r"^[A-Z]{3}$"), name="etg_disb_currency_iso"),
            models.CheckConstraint(
                condition=(
                    models.Q(status="awaiting_approval", approved_by__isnull=True, approved_at__isnull=True)
                    | models.Q(status__in=["approved", "submitted", "unknown", "succeeded", "failed", "cancelled"], approved_by__isnull=False, approved_at__isnull=False)
                ),
                name="etg_disb_approval_state",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status__in=["awaiting_approval", "approved", "cancelled"], submitted_by__isnull=True, submitted_at__isnull=True)
                    | models.Q(status__in=["submitted", "unknown", "succeeded", "failed"], submitted_by__isnull=False, submitted_at__isnull=False)
                ),
                name="etg_disb_submission_state",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="succeeded", provider_transaction_reference__gt="", confirmed_at__isnull=False)
                    | (~models.Q(status="succeeded") & models.Q(confirmed_at__isnull=True))
                ),
                name="etg_disb_success_evidence",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "provider", "created_at"], name="etg_disb_status_provider_idx"),
        ]

    def clean(self):
        self.currency = (self.currency or "").strip().upper()
        if len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValidationError("Disbursement currency must be an uppercase three-letter code.")
        if self.provider not in {"mtn_momo", "airtel_money"}:
            raise ValidationError("Only explicitly supported mobile-money providers can be queued.")
        if not self.recipient_reference.strip() or not self.recipient_masked.strip():
            raise ValidationError("A verified opaque recipient reference and masked destination are required.")
        if self.approved_by_id and self.approved_by_id == self.created_by_id:
            raise ValidationError("The instruction creator cannot approve their own disbursement.")
        if self.submitted_by_id and self.submitted_by_id in {self.created_by_id, self.approved_by_id}:
            raise ValidationError("The disbursement sender must be independent of its creator and approver.")
        if self.status == self.Status.UNKNOWN and not self.submitted_at:
            raise ValidationError("An unknown provider outcome must have a submission record.")
        if self.status == self.Status.SUCCEEDED and not (self.provider_transaction_reference.strip() and self.confirmed_at):
            raise ValidationError("Provider-confirmed success requires a transaction reference and confirmation time.")

    def save(self, *args, **kwargs):
        if self.pk:
            old = type(self).objects.get(pk=self.pk)
            protected = (
                "source_kind", "source_id", "source_reference", "amount", "currency",
                "provider", "recipient_reference", "recipient_masked",
                "recipient_verified_at", "idempotency_key", "created_by_id",
            )
            if any(getattr(old, field) != getattr(self, field) for field in protected):
                raise ValidationError("Disbursement source and recipient snapshots are immutable.")
            if old.status != self.status:
                allowed = {
                    self.Status.AWAITING_APPROVAL: {self.Status.APPROVED},
                    self.Status.APPROVED: {self.Status.SUBMITTED, self.Status.CANCELLED},
                    self.Status.SUBMITTED: {self.Status.UNKNOWN, self.Status.SUCCEEDED, self.Status.FAILED},
                    self.Status.UNKNOWN: {self.Status.SUCCEEDED, self.Status.FAILED},
                }
                if self.status not in allowed.get(old.status, set()):
                    raise ValidationError("This disbursement state transition is not permitted; retries and reversals are blocked.")
        else:
            if self.status != self.Status.AWAITING_APPROVAL:
                raise ValidationError("New disbursement instructions must await independent approval.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Disbursement instructions cannot be deleted.")

    def __str__(self):
        return f"{self.source_kind}:{self.source_id} — {self.amount} {self.currency} ({self.status})"


class DisbursementAttempt(models.Model):
    """Sanitised immutable record of one provider submission attempt."""

    class Outcome(models.TextChoices):
        SUBMITTED = "submitted", "Submitted; awaiting provider result"
        UNKNOWN = "unknown", "Unknown outcome; no retry permitted"
        SUCCEEDED = "succeeded", "Provider-confirmed success"
        FAILED = "failed", "Provider-confirmed failure"

    instruction = models.ForeignKey(DisbursementInstruction, on_delete=models.PROTECT, related_name="attempts")
    attempt_number = models.PositiveSmallIntegerField()
    request_reference = models.CharField(max_length=100, unique=True)
    request_fingerprint = models.CharField(max_length=64)
    outcome = models.CharField(max_length=12, choices=Outcome.choices, default=Outcome.SUBMITTED)
    provider_transaction_reference = models.CharField(max_length=180, blank=True, null=True, unique=True)
    safe_provider_status = models.CharField(max_length=64, blank=True)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="disbursement_attempts_started")
    started_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["attempt_number"]
        constraints = [
            models.UniqueConstraint(fields=["instruction", "attempt_number"], name="etg_disb_attempt_number_once"),
            models.CheckConstraint(condition=models.Q(attempt_number__gt=0), name="etg_disb_attempt_positive"),
        ]

    def save(self, *args, **kwargs):
        if not self.request_fingerprint or len(self.request_fingerprint) != 64:
            raise ValidationError("A SHA-256 request fingerprint is required.")
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            immutable = ("instruction_id", "attempt_number", "request_reference", "request_fingerprint", "started_by_id", "started_at")
            if any(getattr(previous, field) != getattr(self, field) for field in immutable):
                raise ValidationError("Provider attempt identity fields are immutable.")
            allowed = {
                self.Outcome.SUBMITTED: {self.Outcome.UNKNOWN, self.Outcome.SUCCEEDED, self.Outcome.FAILED},
                self.Outcome.UNKNOWN: {self.Outcome.SUCCEEDED, self.Outcome.FAILED},
            }
            if previous.outcome != self.outcome and self.outcome not in allowed.get(previous.outcome, set()):
                raise ValidationError("Provider attempt outcome cannot be reversed or resubmitted.")
            if self.outcome in {self.Outcome.UNKNOWN, self.Outcome.SUCCEEDED, self.Outcome.FAILED} and not self.resolved_at:
                raise ValidationError("A resolved provider attempt requires a resolution timestamp.")
            if self.outcome == self.Outcome.SUCCEEDED and not self.provider_transaction_reference:
                raise ValidationError("Provider success requires a transaction reference.")
        else:
            if self.outcome != self.Outcome.SUBMITTED:
                raise ValidationError("A new provider attempt must begin in submitted state.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Disbursement attempts cannot be deleted.")


class DisbursementEvent(models.Model):
    """Append-only, non-secret audit trail for the disbursement state machine."""

    instruction = models.ForeignKey(DisbursementInstruction, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=32)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="disbursement_events")
    detail = models.CharField(max_length=500, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Disbursement events are append-only.")
        if not isinstance(self.safe_metadata, dict):
            raise ValidationError("Disbursement event metadata must be an object.")
        allowed = {"provider_status", "http_status", "verification_result", "attempt_number"}
        if set(self.safe_metadata) - allowed:
            raise ValidationError("Disbursement event metadata contains unsupported fields.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Disbursement events cannot be deleted.")
