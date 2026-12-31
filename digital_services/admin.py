from django.contrib import admin

from .models import ServiceOffering, ServiceRequest


@admin.register(ServiceOffering)
class ServiceOfferingAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "currency", "starting_price", "is_active", "updated_at")
    list_filter = ("is_active", "category", "currency")
    search_fields = ("title", "summary", "description")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ("project_title", "customer", "offering", "status", "created_at")
    list_filter = ("status", "offering", "created_at")
    search_fields = ("project_title", "customer__username", "customer__email", "requirements")
    readonly_fields = ("customer", "offering", "project_title", "requirements", "contact_email", "contact_phone", "created_at", "updated_at")
