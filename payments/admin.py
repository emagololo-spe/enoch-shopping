from django.contrib import admin

from .models import Payment, PaymentEvent


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "user", "provider", "amount", "currency", "status", "created_at")
    list_filter = ("provider", "status", "currency")
    search_fields = ("reference", "order__id", "user__username")
    readonly_fields = tuple(field.name for field in Payment._meta.fields)


@admin.register(PaymentEvent)
class PaymentEventAdmin(admin.ModelAdmin):
    list_display = ("id", "payment", "event_type", "previous_status", "current_status", "created_at")
    list_filter = ("event_type", "created_at")
    search_fields = ("provider_reference", "payment__reference", "note")
    readonly_fields = tuple(field.name for field in PaymentEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

from .models import CODCashDeclaration, CODDeposit, CODDepositEvent, CODReconciliation, CODReconciliationEvent, CODDepositAllocation, CODDepositAllocationEvent


class CODReadOnlyAdmin(admin.ModelAdmin):
    readonly_fields = tuple(field.name for field in [])
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CODCashDeclaration)
class CODCashDeclarationAdmin(CODReadOnlyAdmin):
    list_display = ("order", "shipment", "courier", "declared_amount", "currency", "submitted_at")
    search_fields = ("order__id", "shipment__tracking_number", "courier__username", "evidence_reference")
    readonly_fields = tuple(field.name for field in CODCashDeclaration._meta.fields)


@admin.register(CODDeposit)
class CODDepositAdmin(CODReadOnlyAdmin):
    list_display = ("provider", "provider_reference", "destination_code", "amount", "currency", "status", "recorded_by", "deposited_at")
    search_fields = ("provider_reference", "destination_code", "statement_evidence_reference")
    readonly_fields = tuple(field.name for field in CODDeposit._meta.fields)


@admin.register(CODReconciliation)
class CODReconciliationAdmin(CODReadOnlyAdmin):
    list_display = ("id", "declaration", "deposit", "matched_amount", "currency", "status", "recorded_by", "approved_by")
    list_filter = ("status", "currency")
    readonly_fields = tuple(field.name for field in CODReconciliation._meta.fields)


@admin.register(CODReconciliationEvent)
class CODReconciliationEventAdmin(CODReadOnlyAdmin):
    list_display = ("reconciliation", "action", "actor", "created_at")
    readonly_fields = tuple(field.name for field in CODReconciliationEvent._meta.fields)


@admin.register(CODDepositEvent)
class CODDepositEventAdmin(CODReadOnlyAdmin):
    list_display = ("deposit", "action", "actor", "created_at")
    readonly_fields = tuple(field.name for field in CODDepositEvent._meta.fields)


@admin.register(CODDepositAllocation)
class CODDepositAllocationAdmin(CODReadOnlyAdmin):
    list_display = ("id", "reconciliation", "deposit", "amount", "currency", "status", "created_by", "approved_by")
    list_filter = ("status", "currency")
    search_fields = ("provider_reference_snapshot", "deposit__provider_reference")


@admin.register(CODDepositAllocationEvent)
class CODDepositAllocationEventAdmin(CODReadOnlyAdmin):
    list_display = ("allocation", "action", "actor", "created_at")
    readonly_fields = tuple(field.name for field in CODDepositAllocationEvent._meta.fields)
