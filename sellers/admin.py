from django.contrib import admin
from django.utils import timezone

from .models import SellerProfile


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "store_name", "user", "status", "commission_rate",
        "commission_agreement_approved", "commission_agreement_reference", "country_code",
    )
    list_filter = ("status", "commission_agreement_approved", "country_code")
    search_fields = ("store_name", "user__username", "user__email")
    readonly_fields = ("created_at", "updated_at")
    actions = ("approve_commission_agreement", "revoke_commission_agreement")

    @admin.action(description="Approve the displayed commission rate for selected sellers")
    def approve_commission_agreement(self, request, queryset):
        queryset.update(commission_agreement_approved=True, updated_at=timezone.now())

    @admin.action(description="Revoke commission agreement approval for selected sellers")
    def revoke_commission_agreement(self, request, queryset):
        queryset.update(commission_agreement_approved=False, updated_at=timezone.now())
