from django.contrib import admin
from .models import (BroadcastStation,
    IntegrationConnection, IntegrationProvider, IntegrationHealthEvent, PartnerOrganisation,
    PartnershipEnquiry, TradeEnquiry, TradeOpportunity, TradePartyProfile, TradeComplianceReview, TradeEvidenceRecord, TradeEvidenceScanEvent, TradeEvidenceAccessEvent, TradeEvidenceDeletionEvent, TradeEvidenceDeletionApproval,
)


@admin.register(IntegrationProvider)
class IntegrationProviderAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "is_listed", "is_enabled")
    list_filter = ("category", "is_listed", "is_enabled")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(IntegrationConnection)
class IntegrationConnectionAdmin(admin.ModelAdmin):
    list_display = ("provider", "status", "credential_reference", "last_verified_at", "updated_by", "updated_at")
    list_filter = ("status", "provider__category")
    search_fields = ("provider__name", "credential_reference")
    readonly_fields = ("provider", "status", "credential_reference", "configuration_note", "last_verified_at", "updated_by", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    fields = ("provider", "status", "credential_reference", "configuration_note", "last_verified_at", "updated_by", "updated_at")


@admin.register(PartnerOrganisation)
class PartnerOrganisationAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "sector", "status", "is_public", "verified_at")
    list_filter = ("status", "is_public", "country", "sector")
    search_fields = ("name", "country", "sector")
    readonly_fields = ("created_at", "updated_at")


@admin.register(PartnershipEnquiry)
class PartnershipEnquiryAdmin(admin.ModelAdmin):
    list_display = ("organisation_name", "country", "partnership_type", "status", "created_at", "reviewed_by")
    list_filter = ("status", "partnership_type", "country")
    search_fields = ("organisation_name", "contact_name", "email")
    readonly_fields = ("contact_name", "email", "organisation_name", "country", "partnership_type", "message", "created_at")


@admin.register(TradeOpportunity)
class TradeOpportunityAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "origin_country", "destination_country", "status", "is_public", "published_at", "expires_on")
    list_filter = ("kind", "status", "is_public", "origin_country", "destination_country")
    search_fields = ("title", "product_or_sector", "origin_country", "destination_country")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Opportunity", {"fields": ("title", "kind", "product_or_sector", "origin_country", "destination_country", "summary", "description", "quantity_and_terms")}),
        ("Commercial details (staff only)", {"fields": ("indicative_price", "currency", "contact_email")}),
        ("Publication controls", {"fields": ("status", "is_public", "published_at", "expires_on")}),
        ("Audit", {"fields": ("created_by", "created_at", "updated_at")}),
    )


@admin.register(TradeEnquiry)
class TradeEnquiryAdmin(admin.ModelAdmin):
    list_display = ("contact_name", "organisation_name", "country", "enquiry_type", "status", "created_at", "reviewed_by")
    list_filter = ("status", "enquiry_type", "country")
    search_fields = ("contact_name", "email", "organisation_name", "message")
    readonly_fields = ("opportunity", "contact_name", "email", "organisation_name", "country", "enquiry_type", "message", "created_at")


@admin.register(TradePartyProfile)
class TradePartyProfileAdmin(admin.ModelAdmin):
    list_display = ("organisation_name", "country", "party_type", "sector", "verification_status", "is_public", "reviewed_by")
    list_filter = ("verification_status", "party_type", "country", "sector", "is_public")
    search_fields = ("organisation_name", "contact_name", "contact_email", "country")
    readonly_fields = ("created_at", "updated_at", "reviewed_at", "verified_at")


@admin.register(TradeComplianceReview)
class TradeComplianceReviewAdmin(admin.ModelAdmin):
    list_display = ("opportunity", "status", "reviewed_by", "reviewed_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("opportunity__title", "origin_country_checks", "destination_country_checks")
    readonly_fields = ("created_at", "updated_at", "reviewed_at")



@admin.register(TradeEvidenceRecord)
class TradeEvidenceRecordAdmin(admin.ModelAdmin):
    list_display = ("title", "document_type", "compliance_review", "review_status", "retention_until", "legal_hold", "storage_deletion_status", "storage_backend", "recorded_by", "reviewed_by")
    search_fields = ("title", "reference_number", "compliance_review__opportunity__title")
    readonly_fields = ("created_at", "updated_at", "recorded_by", "reviewed_by", "reviewed_at", "scan_status", "scanner_name", "scan_reference", "scanned_at", "legal_hold_set_by", "legal_hold_set_at", "storage_deleted_at", "storage_deletion_status")
    list_filter = ("document_type", "review_status", "storage_backend", "legal_hold", "storage_deletion_status")

    def save_model(self, request, obj, form, change):
        from django.utils import timezone
        if obj.legal_hold:
            if not obj.legal_hold_reason.strip():
                from django.core.exceptions import ValidationError
                raise ValidationError({"legal_hold_reason": "A reason is required to place a legal hold."})
            if not change or "legal_hold" in form.changed_data:
                obj.legal_hold_set_by = request.user
                obj.legal_hold_set_at = timezone.now()
        super().save_model(request, obj, form, change)



@admin.register(TradeEvidenceScanEvent)
class TradeEvidenceScanEventAdmin(admin.ModelAdmin):
    list_display = ("evidence", "scanner_name", "outcome", "completed_at", "created_at")
    list_filter = ("outcome", "scanner_name")
    search_fields = ("evidence__title", "scan_reference", "scanner_name")
    readonly_fields = ("evidence", "scanner_name", "scan_reference", "outcome", "completed_at", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TradeEvidenceDeletionEvent)
class TradeEvidenceDeletionEventAdmin(admin.ModelAdmin):
    list_display = ("evidence", "action", "approved_by", "reason", "occurred_at")
    list_filter = ("action", "occurred_at")
    search_fields = ("evidence__title", "object_key", "approved_by__username", "reason")
    readonly_fields = ("evidence", "action", "object_key", "sha256_checksum", "approved_by", "reason", "detail", "occurred_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TradeEvidenceAccessEvent)
class TradeEvidenceAccessEventAdmin(admin.ModelAdmin):
    list_display = ("evidence", "accessed_by", "delivery_method", "accessed_at")
    list_filter = ("delivery_method", "accessed_at")
    search_fields = ("evidence__title", "accessed_by__username", "storage_key")
    readonly_fields = ("evidence", "accessed_by", "storage_key", "delivery_method", "accessed_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



@admin.register(TradeEvidenceDeletionApproval)
class TradeEvidenceDeletionApprovalAdmin(admin.ModelAdmin):
    list_display = ("evidence", "approved_by", "reason", "approved_at", "used_at")
    search_fields = ("evidence__title", "approved_by__username", "reason")
    readonly_fields = ("approved_by", "approved_at", "used_at")
    fields = ("evidence", "reason", "approved_by", "approved_at", "used_at")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        from django.core.exceptions import ValidationError
        if not request.user.is_superuser:
            raise ValidationError("Only a superuser can authorise evidence deletion.")
        obj.approved_by = request.user
        super().save_model(request, obj, form, change)


from . import request_admin  # noqa: F401


@admin.register(IntegrationHealthEvent)
class IntegrationHealthEventAdmin(admin.ModelAdmin):
    list_display = ("connection", "outcome", "source", "error_code", "checked_by", "checked_at")
    list_filter = ("outcome", "source", "error_code", "checked_at")
    search_fields = ("connection__provider__name", "error_code", "checked_by__username")
    readonly_fields = tuple(field.name for field in IntegrationHealthEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BroadcastStation)
class BroadcastStationAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "media_type", "is_verified", "is_listed", "last_checked_at")
    list_filter = ("media_type", "country", "is_verified", "is_listed")
    search_fields = ("name", "country", "language")
    readonly_fields = ("verified_at", "created_at", "updated_at")
    fieldsets = (
        ("Station details", {"fields": ("name", "country", "language", "media_type")}),
        ("Publisher links", {"fields": ("website_url", "public_stream_url")}),
        ("Publication controls", {"fields": ("is_verified", "is_listed", "verified_at", "last_checked_at")}),
        ("Internal note", {"fields": ("editorial_note",)}),
    )
