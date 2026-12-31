from django.contrib import admin
from .models import AIProviderConfig, AgentGatewayAuditEvent, Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("role", "content", "created_at")
    can_delete = False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "division", "title", "is_archived", "updated_at")
    list_filter = ("division", "is_archived")
    search_fields = ("owner__email", "title")
    readonly_fields = ("owner", "division", "title", "is_archived", "created_at", "updated_at")
    inlines = (MessageInline,)
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AIProviderConfig)
class AIProviderConfigAdmin(admin.ModelAdmin):
    list_display = ("name", "model_name", "status", "credential_reference", "updated_by", "updated_at")
    readonly_fields = ("name", "model_name", "api_base_url", "credential_reference", "status", "updated_by", "updated_at")
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentGatewayAuditEvent)
class AgentGatewayAuditEventAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "actor", "action", "outcome", "response_status", "result_count", "request_id")
    list_filter = ("outcome", "action", "response_status")
    readonly_fields = ("actor", "request_id", "action", "outcome", "response_status", "result_count", "occurred_at")
    ordering = ("-occurred_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
