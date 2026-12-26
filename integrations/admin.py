from django.contrib import admin
from .models import IntegrationConnection, IntegrationProvider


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
    readonly_fields = ("last_verified_at", "updated_by", "updated_at")
    fields = ("provider", "status", "credential_reference", "configuration_note", "last_verified_at", "updated_by", "updated_at")
