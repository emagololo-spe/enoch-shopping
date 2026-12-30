from django.contrib import admin

from .request_models import IntegrationRequest, IntegrationRequestEvent, IntegrationRequestReview, IntegrationReleaseGate, IntegrationReleaseGateEvent


@admin.register(IntegrationRequest)
class IntegrationRequestAdmin(admin.ModelAdmin):
    list_display = ("product_slug", "capability_name", "status", "created_by", "assigned_reviewer", "submitted_at")
    list_filter = ("status", "data_classification", "requires_security_review", "requires_finance_compliance_review")
    search_fields = ("product_slug", "capability_name", "provider_name", "created_by__username")
    readonly_fields = tuple(field.name for field in IntegrationRequest._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(IntegrationRequestEvent)
class IntegrationRequestEventAdmin(admin.ModelAdmin):
    list_display = ("request", "action", "actor", "from_status", "to_status", "created_at")
    readonly_fields = tuple(field.name for field in IntegrationRequestEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(IntegrationRequestReview)
class IntegrationRequestReviewAdmin(admin.ModelAdmin):
    list_display = ("request", "review_type", "reviewer", "status", "assigned_by", "assigned_at", "reviewed_at")
    list_filter = ("review_type", "status")
    search_fields = ("request__capability_name", "reviewer__username")
    readonly_fields = tuple(field.name for field in IntegrationRequestReview._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(IntegrationReleaseGate)
class IntegrationReleaseGateAdmin(admin.ModelAdmin):
    list_display = ("request", "status", "assessed_by", "assessed_at")
    list_filter = ("status", "sandbox_tested", "contract_tests_passed")
    search_fields = ("request__capability_name", "request__product_slug")
    readonly_fields = tuple(field.name for field in IntegrationReleaseGate._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(IntegrationReleaseGateEvent)
class IntegrationReleaseGateEventAdmin(admin.ModelAdmin):
    list_display = ("gate", "action", "actor", "created_at")
    readonly_fields = tuple(field.name for field in IntegrationReleaseGateEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
