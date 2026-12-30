from django.contrib import admin, messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from users.access_control import has_division_access

from .models import (
    SellerAppeal, SellerAppealEvent, SellerProfile, SellerPayout,
    SellerPayoutEvent, SellerVerificationEvent,
    SellerCaseReview, SellerCaseReviewEvent,
    SellerCaseEvidence, SellerCaseEvidenceEvent, SellerCaseEvidenceAccessEvent,
)


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "store_name", "user", "status", "commission_rate",
        "commission_agreement_approved", "commission_agreement_reference",
        "country_code", "store_location_verified",
    )
    list_filter = ("status", "commission_agreement_approved", "country_code", "store_location_verified")
    search_fields = (
        "store_name", "user__username", "user__email",
        "commission_agreement_reference",
    )
    readonly_fields = ("created_at", "updated_at", "store_location_verified", "store_location_verified_at", "store_location_verified_by")
    actions = ("approve_commission_agreement", "revoke_commission_agreement")

    def has_module_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_add_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "supervisor"))

    def has_change_permission(self, request, obj=None):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "supervisor"))

    def has_delete_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        fields.append("status")
        if not request.user.is_superuser:
            fields.extend((
                "status",
                "commission_rate",
                "commission_agreement_reference",
                "commission_agreement_approved",
            ))
        return tuple(dict.fromkeys(fields))

    def save_model(self, request, obj, form, change):
        previous_status = None
        if change:
            previous_status = SellerProfile.objects.only("status").get(pk=obj.pk).status
            if previous_status != obj.status:
                self.message_user(
                    request,
                    "Seller status must be changed through the audited seller verification workflow.",
                    level=messages.ERROR,
                )
                obj.status = previous_status
                return
        super().save_model(request, obj, form, change)
        if change and previous_status != obj.status:
            LogEntry.objects.create(
                user=request.user,
                content_type=ContentType.objects.get_for_model(SellerProfile),
                object_id=str(obj.pk),
                object_repr=str(obj),
                action_flag=CHANGE,
                change_message=(
                    f"Group Owner changed seller status from {previous_status} "
                    f"to {obj.status}. Review the seller record for supporting evidence."
                ),
            )

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not request.user.is_superuser:
            actions.pop("approve_commission_agreement", None)
            actions.pop("revoke_commission_agreement", None)
        return actions

    @admin.action(description="Approve commission agreement when an agreement reference is recorded")
    def approve_commission_agreement(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only the Group Owner can approve or revoke seller commission agreements.", level=messages.ERROR)
            return
        eligible = queryset.exclude(commission_agreement_reference="")
        skipped = queryset.filter(commission_agreement_reference="").exists()
        content_type = ContentType.objects.get_for_model(SellerProfile)
        for seller in eligible:
            seller.commission_agreement_approved = True
            seller.save(update_fields=["commission_agreement_approved", "updated_at"])
            LogEntry.objects.create(
                user=request.user,
                content_type=content_type,
                object_id=str(seller.pk),
                object_repr=str(seller),
                action_flag=CHANGE,
                change_message="Group Owner approved the recorded seller commission agreement.",
            )
        if skipped:
            self.message_user(
                request,
                "Some sellers were not approved: record their signed agreement reference first.",
                level=messages.WARNING,
            )

    @admin.action(description="Revoke commission agreement approval for selected sellers")
    def revoke_commission_agreement(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only the Group Owner can approve or revoke seller commission agreements.", level=messages.ERROR)
            return
        content_type = ContentType.objects.get_for_model(SellerProfile)
        for seller in queryset:
            seller.commission_agreement_approved = False
            seller.save(update_fields=["commission_agreement_approved", "updated_at"])
            LogEntry.objects.create(
                user=request.user,
                content_type=content_type,
                object_id=str(seller.pk),
                object_repr=str(seller),
                action_flag=CHANGE,
                change_message="Group Owner revoked seller commission agreement approval.",
            )


@admin.register(SellerPayout)
class SellerPayoutAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return has_division_access(request.user, "finance", "viewer")

    def has_view_permission(self, request, obj=None):
        return has_division_access(request.user, "finance", "viewer")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return has_division_access(request.user, "finance", "supervisor")

    def has_delete_permission(self, request, obj=None):
        return False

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

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj and obj.status in (
            SellerPayout.Status.PAID,
            SellerPayout.Status.FAILED,
            SellerPayout.Status.CANCELLED,
        ):
            return tuple(field.name for field in self.model._meta.fields)
        return tuple(fields)

    def save_model(self, request, obj, form, change):
        previous_status = None
        if change:
            previous_status = SellerPayout.objects.only("status").get(pk=obj.pk).status
            allowed_transitions = {
                SellerPayout.Status.PENDING: {
                    SellerPayout.Status.PROCESSING,
                    SellerPayout.Status.CANCELLED,
                },
                SellerPayout.Status.PROCESSING: {
                    SellerPayout.Status.PAID,
                    SellerPayout.Status.FAILED,
                    SellerPayout.Status.CANCELLED,
                },
                SellerPayout.Status.PAID: set(),
                SellerPayout.Status.FAILED: set(),
                SellerPayout.Status.CANCELLED: set(),
            }
            if obj.status != previous_status and obj.status not in allowed_transitions[previous_status]:
                self.message_user(
                    request,
                    "Invalid payout transition. Paid, failed and cancelled payouts are terminal.",
                    level=messages.ERROR,
                )
                return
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
        if change and previous_status != obj.status and obj.status == SellerPayout.Status.PAID:
            from group_finance.services import settle_seller_payout
            settle_seller_payout(obj.pk, request.user)
        if change and previous_status != obj.status:
            note = obj.rejection_reason.strip() if obj.status in (
                SellerPayout.Status.FAILED,
                SellerPayout.Status.CANCELLED,
            ) else ""
            SellerPayoutEvent.objects.create(
                payout=obj,
                event_type=SellerPayoutEvent.EventType.STATUS_CHANGED,
                previous_status=previous_status,
                new_status=obj.status,
                actor=request.user,
                note=note[:500],
            )


@admin.register(SellerPayoutEvent)
class SellerPayoutEventAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return has_division_access(request.user, "finance", "viewer")

    def has_view_permission(self, request, obj=None):
        return has_division_access(request.user, "finance", "viewer")

    list_display = ("payout", "event_type", "previous_status", "new_status", "actor", "created_at")
    list_filter = ("event_type", "new_status", "created_at")
    search_fields = ("payout__seller__store_name", "actor__username", "note")
    readonly_fields = (
        "payout", "event_type", "previous_status", "new_status",
        "actor", "note", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerVerificationEvent)
class SellerVerificationEventAdmin(admin.ModelAdmin):
    list_display = ("seller", "previous_status", "new_status", "actor", "created_at")
    list_filter = ("new_status", "identity_checked", "business_checked", "contact_checked", "location_checked")
    search_fields = ("seller__store_name", "actor__username", "reason", "evidence_reference")
    readonly_fields = tuple(field.name for field in SellerVerificationEvent._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerAppeal)
class SellerAppealAdmin(admin.ModelAdmin):
    list_display = ("seller", "status", "submitted_by", "reviewer", "created_at", "reviewed_at")
    list_filter = ("status", "created_at")
    search_fields = ("seller__store_name", "submitted_by__username", "reason", "decision_note")
    readonly_fields = tuple(field.name for field in SellerAppeal._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerAppealEvent)
class SellerAppealEventAdmin(admin.ModelAdmin):
    list_display = ("appeal", "previous_status", "new_status", "actor", "created_at")
    list_filter = ("new_status", "created_at")
    search_fields = ("appeal__seller__store_name", "actor__username", "note")
    readonly_fields = tuple(field.name for field in SellerAppealEvent._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser or has_division_access(request.user, "shopping", "viewer"))

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



@admin.register(SellerCaseReview)
class SellerCaseReviewAdmin(admin.ModelAdmin):
    """Private investigation findings are visible only to the Group Owner."""

    list_display = ("seller", "reviewer", "status", "recommendation", "submitted_at", "updated_at")
    list_filter = ("status", "recommendation", "created_at")
    search_fields = ("seller__store_name", "reviewer__username", "findings")
    readonly_fields = tuple(field.name for field in SellerCaseReview._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerCaseReviewEvent)
class SellerCaseReviewEventAdmin(admin.ModelAdmin):
    """Owner-only read-only investigation and assignment history."""

    list_display = ("seller", "event_type", "actor", "reviewer", "created_at")
    list_filter = ("event_type", "created_at")
    search_fields = ("seller__store_name", "actor__username", "reviewer__username", "note", "findings_snapshot")
    readonly_fields = tuple(field.name for field in SellerCaseReviewEvent._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



@admin.register(SellerCaseEvidence)
class SellerCaseEvidenceAdmin(admin.ModelAdmin):
    list_display = ("seller", "appeal", "evidence_type", "asset", "uploaded_by", "created_at")
    list_filter = ("evidence_type", "created_at")
    search_fields = ("seller__store_name", "uploaded_by__username", "description")
    readonly_fields = tuple(field.name for field in SellerCaseEvidence._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerCaseEvidenceEvent)
class SellerCaseEvidenceEventAdmin(admin.ModelAdmin):
    list_display = ("evidence", "actor", "action", "created_at")
    readonly_fields = tuple(field.name for field in SellerCaseEvidenceEvent._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SellerCaseEvidenceAccessEvent)
class SellerCaseEvidenceAccessEventAdmin(admin.ModelAdmin):
    list_display = ("evidence", "actor", "created_at")
    readonly_fields = tuple(field.name for field in SellerCaseEvidenceAccessEvent._meta.fields)

    def has_module_permission(self, request):
        return bool(request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
