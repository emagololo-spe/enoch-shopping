from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (User, CustomerVerificationCredential, OneTimeCode, CustomerDataRightsRequest, CustomerDataRightsEvent, ETGStaffTask, ETGStaffTaskEvent, ETGStaffAttendance, ETGStaffLeaveRequest, ETGStaffLeaveEvent, ETGAccessControlEvent, ETGProductOwnerAppointment)
admin.site.register(User, UserAdmin)


@admin.register(CustomerVerificationCredential)
class CustomerVerificationCredentialAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "token_hint", "created_at", "expires_at", "revoked_at")
    search_fields = ("user__email", "user__username", "token_hint")
    readonly_fields = ("token_hash", "token_hint", "created_at", "expires_at", "revoked_at", "last_used_at")


@admin.register(OneTimeCode)
class OneTimeCodeAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "purpose", "channel", "created_at", "expires_at", "consumed_at", "attempts")
    search_fields = ("user__email", "user__username")
    readonly_fields = tuple(field.name for field in OneTimeCode._meta.fields)



@admin.register(CustomerDataRightsRequest)
class CustomerDataRightsRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "requester", "request_type", "status", "received_at", "assigned_to", "closed_at")
    list_filter = ("request_type", "status", "received_at")
    search_fields = ("requester__username", "requester__email", "description", "affected_data")
    readonly_fields = ("requester", "request_type", "description", "affected_data", "received_at", "updated_at", "closed_at")
    fields = (
        "requester", "request_type", "description", "affected_data",
        "status", "staff_note", "assigned_to", "received_at", "updated_at", "closed_at",
    )

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        from django.utils import timezone
        from .models import CustomerDataRightsEvent
        previous_status = ""
        previous_note = ""
        if change:
            previous = CustomerDataRightsRequest.objects.get(pk=obj.pk)
            previous_status = previous.status
            previous_note = previous.staff_note
        if obj.status in (
            CustomerDataRightsRequest.Status.COMPLETED,
            CustomerDataRightsRequest.Status.REJECTED,
            CustomerDataRightsRequest.Status.WITHDRAWN,
        ):
            obj.closed_at = obj.closed_at or timezone.now()
        else:
            obj.closed_at = None
        if obj.status != previous_status and not obj.assigned_to_id:
            obj.assigned_to = request.user
        super().save_model(request, obj, form, change)
        if obj.status != previous_status or obj.staff_note != previous_note:
            note = obj.staff_note.strip()[:1000] if obj.staff_note != previous_note else "Request status updated by authorised staff."
            CustomerDataRightsEvent.objects.create(
                request=obj, actor=request.user, previous_status=previous_status,
                new_status=obj.status, note=note,
            )
            if obj.status != previous_status:
                from .privacy_notifications import notify_privacy_request_customer
                notify_privacy_request_customer(obj)


@admin.register(CustomerDataRightsEvent)
class CustomerDataRightsEventAdmin(admin.ModelAdmin):
    list_display = ("request", "actor", "previous_status", "new_status", "occurred_at")
    list_filter = ("new_status", "occurred_at")
    search_fields = ("request__requester__username", "request__requester__email", "note")
    readonly_fields = ("request", "actor", "previous_status", "new_status", "note", "occurred_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(ETGStaffTask)
class ETGStaffTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "division", "assigned_to", "status", "priority", "due_date", "updated_at")
    list_filter = ("division", "status", "priority")
    search_fields = ("title", "description", "assigned_to__username", "created_by__username")
    readonly_fields = ("created_at", "updated_at", "completed_at")


@admin.register(ETGStaffTaskEvent)
class ETGStaffTaskEventAdmin(admin.ModelAdmin):
    list_display = ("task", "actor", "action", "previous_status", "new_status", "occurred_at")
    list_filter = ("action", "new_status", "occurred_at")
    search_fields = ("task__title", "actor__username", "note")
    readonly_fields = tuple(field.name for field in ETGStaffTaskEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(ETGStaffAttendance)
class ETGStaffAttendanceAdmin(admin.ModelAdmin):
    list_display = ("staff_member", "work_date", "checked_in_at", "checked_out_at")
    list_filter = ("work_date",)
    search_fields = ("staff_member__username", "staff_member__email")
    readonly_fields = tuple(field.name for field in ETGStaffAttendance._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ETGStaffLeaveRequest)
class ETGStaffLeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("staff_member", "start_date", "end_date", "status", "reviewed_by", "submitted_at")
    list_filter = ("status", "start_date")
    search_fields = ("staff_member__username", "staff_member__email", "reason")
    readonly_fields = tuple(field.name for field in ETGStaffLeaveRequest._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ETGStaffLeaveEvent)
class ETGStaffLeaveEventAdmin(admin.ModelAdmin):
    list_display = ("request", "actor", "action", "previous_status", "new_status", "occurred_at")
    list_filter = ("action", "new_status", "occurred_at")
    readonly_fields = tuple(field.name for field in ETGStaffLeaveEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ETGAccessControlEvent)
class ETGAccessControlEventAdmin(admin.ModelAdmin):
    list_display = ("action", "actor", "target", "division", "role", "occurred_at")
    list_filter = ("action", "division", "occurred_at")
    search_fields = ("actor__username", "target__username", "target__email", "note")
    readonly_fields = tuple(field.name for field in ETGAccessControlEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ETGProductOwnerAppointment)
class ETGProductOwnerAppointmentAdmin(admin.ModelAdmin):
    list_display = ("product_slug", "owner", "appointed_by", "appointed_at", "is_active", "revoked_at", "revoked_by")
    list_filter = ("is_active", "product_slug", "appointed_at")
    search_fields = ("product_slug", "owner__username", "owner__email", "appointed_by__username")
    readonly_fields = tuple(field.name for field in ETGProductOwnerAppointment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
