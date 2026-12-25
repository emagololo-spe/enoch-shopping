from django.contrib import admin, messages
from django.utils import timezone

from .models import SellerProfile, SellerPayout


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "store_name", "user", "status", "commission_rate",
        "commission_agreement_approved", "commission_agreement_reference",
        "country_code",
    )
    list_filter = ("status", "commission_agreement_approved", "country_code")
    search_fields = (
        "store_name", "user__username", "user__email",
        "commission_agreement_reference",
    )
    readonly_fields = ("created_at", "updated_at")
    actions = ("approve_commission_agreement", "revoke_commission_agreement")

    @admin.action(description="Approve commission agreement when an agreement reference is recorded")
    def approve_commission_agreement(self, request, queryset):
        eligible = queryset.exclude(commission_agreement_reference="")
        skipped = queryset.filter(commission_agreement_reference="").exists()
        eligible.update(commission_agreement_approved=True, updated_at=timezone.now())
        if skipped:
            self.message_user(
                request,
                "Some sellers were not approved: record their signed agreement reference first.",
                level=messages.WARNING,
            )

    @admin.action(description="Revoke commission agreement approval for selected sellers")
    def revoke_commission_agreement(self, request, queryset):
        queryset.update(commission_agreement_approved=False, updated_at=timezone.now())


@admin.register(SellerPayout)
class SellerPayoutAdmin(admin.ModelAdmin):
    list_display = (
        "id", "seller", "amount", "currency", "status", "payout_method",
        "created_at", "reviewed_at", "settled_at",
    )
    list_filter = ("status", "currency", "payout_method", "created_at")
    search_fields = (
        "seller__store_name", "seller__user__username",
        "idempotency_key", "provider_reference", "settlement_evidence_reference",
    )
    readonly_fields = (
        "seller", "amount", "currency", "payout_method",
        "destination_reference", "idempotency_key", "created_at", "paid_at",
    )
    fields = (
        "seller", "amount", "currency", "status", "payout_method",
        "destination_reference", "idempotency_key", "provider_reference",
        "settlement_evidence_reference", "refund_reconciliation_reference",
        "rejection_reason", "reviewed_by", "reviewed_at",
        "settled_by", "settled_at", "created_at", "paid_at",
    )

    def save_model(self, request, obj, form, change):
        if obj.status in (
            SellerPayout.Status.PROCESSING,
            SellerPayout.Status.FAILED,
            SellerPayout.Status.CANCELLED,
        ):
            if obj.reviewed_by_id is None:
                obj.reviewed_by = request.user
            if obj.reviewed_at is None:
                obj.reviewed_at = timezone.now()
        if obj.status == SellerPayout.Status.PAID:
            evidence_complete = all((
                obj.provider_reference.strip(),
                obj.settlement_evidence_reference.strip(),
                obj.refund_reconciliation_reference.strip(),
            ))
            if not evidence_complete:
                self.message_user(
                    request,
                    "Cannot mark paid: enter settlement, evidence and refund-reconciliation references.",
                    level=messages.ERROR,
                )
                return
            obj.settled_by = request.user
            obj.settled_at = timezone.now()
        super().save_model(request, obj, form, change)
