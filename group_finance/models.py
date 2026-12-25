from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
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
