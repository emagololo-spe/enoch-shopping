from django.contrib import admin
from django.core.exceptions import PermissionDenied

from .models import OrderTaxSnapshot


@admin.register(OrderTaxSnapshot)
class OrderTaxSnapshotAdmin(admin.ModelAdmin):
    list_display = (
        "order", "jurisdiction_country", "currency", "status",
        "tax_amount", "recorded_at",
    )
    list_filter = ("status", "currency", "jurisdiction_country")
    search_fields = ("order__id", "jurisdiction_country", "rule_code")
    readonly_fields = tuple(field.name for field in OrderTaxSnapshot._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
