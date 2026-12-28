from django.contrib import admin

from .models import BusinessDivision, ExpenseCategory, Budget, Expense, FinanceAuditEvent


@admin.register(BusinessDivision)
class BusinessDivisionAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")
    list_filter = ("is_active",)


@admin.register(ExpenseCategory)
class ExpenseCategoryAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")
    list_filter = ("is_active",)


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = ("division", "category", "period_start", "period_end", "amount", "currency", "status")
    list_filter = ("status", "currency", "division")
    readonly_fields = ("division", "category", "period_start", "period_end", "amount", "currency", "status", "created_by", "approved_by", "approved_at", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("division", "category", "amount", "currency", "expense_date", "status", "submitted_by")
    list_filter = ("status", "currency", "division", "category")
    search_fields = ("description", "payment_reference", "evidence_reference")
    readonly_fields = (
        "division", "category", "description", "amount", "currency", "expense_date",
        "status", "submitted_by", "reviewed_by", "reviewed_at", "review_note",
        "paid_by", "paid_at", "payment_reference", "evidence_reference",
        "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FinanceAuditEvent)
class FinanceAuditEventAdmin(admin.ModelAdmin):
    list_display = ("entity_type", "object_id", "action", "actor", "created_at")
    list_filter = ("entity_type", "action", "created_at")
    readonly_fields = ("entity_type", "object_id", "action", "actor", "note", "metadata", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import IncomeRecord


@admin.register(IncomeRecord)
class IncomeRecordAdmin(admin.ModelAdmin):
    list_display = ("division", "description", "amount", "currency", "income_date", "status", "recorded_by", "verified_by")
    list_filter = ("status", "currency", "division", "income_date")
    search_fields = ("description", "source_reference", "evidence_reference")
    readonly_fields = (
        "division", "description", "amount", "currency", "income_date",
        "source_reference", "evidence_reference", "status", "recorded_by",
        "verified_by", "verified_at", "verification_note", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import AssetRecord


@admin.register(AssetRecord)
class AssetRecordAdmin(admin.ModelAdmin):
    list_display = ("asset_tag", "name", "asset_type", "division", "acquisition_cost", "currency", "condition", "acquired_on")
    list_filter = ("division", "asset_type", "condition", "currency")
    search_fields = ("asset_tag", "name", "serial_number", "source_reference", "evidence_reference")
    readonly_fields = (
        "division", "asset_tag", "asset_type", "name", "description",
        "manufacturer", "model_number", "serial_number", "acquired_on",
        "acquisition_cost", "currency", "condition", "location", "custodian_name",
        "source_reference", "evidence_reference", "recorded_by", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

from .models import AssetEvent


@admin.register(AssetEvent)
class AssetEventAdmin(admin.ModelAdmin):
    list_display = ("asset", "event_type", "event_date", "status", "submitted_by", "reviewed_by")
    list_filter = ("event_type", "status", "event_date")
    search_fields = ("asset__asset_tag", "description", "source_reference", "evidence_reference")
    readonly_fields = (
        "asset", "event_type", "event_date", "description", "previous_custodian",
        "new_custodian", "previous_location", "new_location", "condition",
        "service_provider", "cost", "currency", "source_reference", "evidence_reference",
        "status", "submitted_by", "reviewed_by", "reviewed_at", "review_note", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import LedgerAccount, JournalEntry, JournalLine


@admin.register(LedgerAccount)
class LedgerAccountAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "account_type", "normal_balance", "is_active", "is_system")
    list_filter = ("account_type", "normal_balance", "is_active", "is_system")
    search_fields = ("code", "name")
    readonly_fields = ("code", "name", "account_type", "normal_balance", "description", "is_active", "is_system", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class JournalLineInline(admin.TabularInline):
    model = JournalLine
    extra = 0
    can_delete = False
    readonly_fields = ("account", "debit", "credit", "memo")


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ("reference", "entry_date", "currency", "status", "created_by", "posted_by", "posted_at")
    list_filter = ("status", "currency", "entry_date")
    search_fields = ("reference", "description")
    readonly_fields = ("reference", "entry_date", "description", "currency", "status", "created_by", "posted_by", "posted_at", "created_at")
    inlines = [JournalLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import LedgerPostingMap


@admin.register(LedgerPostingMap)
class LedgerPostingMapAdmin(admin.ModelAdmin):
    list_display = ("source_type", "debit_account", "credit_account", "is_active", "updated_at")
    list_filter = ("source_type", "is_active")


from .models import MarketplaceCommissionPostingMap


@admin.register(MarketplaceCommissionPostingMap)
class MarketplaceCommissionPostingMapAdmin(admin.ModelAdmin):
    list_display = ("clearing_asset_account", "commission_income_account", "seller_payable_account", "is_active", "updated_at")


from .models import EmployeePaymentProfile, StaffCompensation, PayrollRun, PayrollLine, PayrollEvent


@admin.register(EmployeePaymentProfile)
class EmployeePaymentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "method", "masked_destination", "is_verified", "verified_by", "verified_at")
    list_filter = ("method", "is_verified")
    search_fields = ("user__username", "user__email", "masked_destination")
    readonly_fields = ("user", "method", "masked_destination", "provider_recipient_reference", "is_verified", "verified_by", "verified_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StaffCompensation)
class StaffCompensationAdmin(admin.ModelAdmin):
    list_display = ("employee", "base_salary", "currency", "frequency", "effective_from", "is_active", "approved_by")
    list_filter = ("currency", "frequency", "is_active")
    search_fields = ("employee__username", "employee__email")
    readonly_fields = ("employee", "base_salary", "currency", "frequency", "effective_from", "is_active", "created_by", "approved_by", "approved_at", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PayrollLineInline(admin.TabularInline):
    model = PayrollLine
    extra = 0
    can_delete = False
    readonly_fields = ("employee", "gross_amount", "deductions", "net_amount", "currency", "status", "payment_reference", "evidence_reference", "paid_by", "paid_at")


@admin.register(PayrollRun)
class PayrollRunAdmin(admin.ModelAdmin):
    list_display = ("id", "period_start", "period_end", "pay_date", "currency", "total_amount", "status", "created_by", "approved_by")
    list_filter = ("status", "currency")
    readonly_fields = ("period_start", "period_end", "pay_date", "currency", "total_amount", "status", "created_by", "approved_by", "approved_at", "created_at")
    inlines = [PayrollLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PayrollEvent)
class PayrollEventAdmin(admin.ModelAdmin):
    list_display = ("run", "action", "actor", "created_at")
    readonly_fields = ("run", "actor", "action", "note", "metadata", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import DeliveryFeePostingMap


@admin.register(DeliveryFeePostingMap)
class DeliveryFeePostingMapAdmin(admin.ModelAdmin):
    list_display = ("clearing_asset_account", "delivery_income_account", "is_active", "updated_at")
    list_filter = ("is_active",)


from .models import CourierPayablePostingMap


@admin.register(CourierPayablePostingMap)
class CourierPayablePostingMapAdmin(admin.ModelAdmin):
    list_display = (
        "courier_expense_account", "courier_payable_account",
        "clearing_asset_account", "is_active", "updated_at",
    )
    list_filter = ("is_active",)
