from django.contrib import admin
from .models import SupportTicket, TicketReply


class TicketReplyInline(admin.TabularInline):
    model = TicketReply
    extra = 0
    readonly_fields = ("author", "body", "created_at")
    can_delete = False


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ("id", "subject", "requester", "status", "priority", "assigned_to", "created_at", "updated_at")
    list_filter = ("status", "priority", "category")
    search_fields = ("subject", "requester__username", "requester__email")
    readonly_fields = ("requester", "subject", "category", "created_at", "updated_at", "resolved_at")
    inlines = (TicketReplyInline,)


@admin.register(TicketReply)
class TicketReplyAdmin(admin.ModelAdmin):
    list_display = ("ticket", "author", "created_at")
    readonly_fields = ("ticket", "author", "body", "created_at")
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
