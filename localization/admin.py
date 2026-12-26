from django.contrib import admin
from django.utils import timezone
from .models import Country, CurrencyRate, CountryMarketProfile, TaxRule


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "currency", "language", "active")
    search_fields = ("name", "code")


@admin.register(CurrencyRate)
class CurrencyRateAdmin(admin.ModelAdmin):
    list_display = ("base", "quote", "rate", "source", "effective_at", "expires_at", "is_active")
    list_filter = ("source", "is_active", "base", "quote")
    search_fields = ("base", "quote", "source_reference")


@admin.register(CountryMarketProfile)
class CountryMarketProfileAdmin(admin.ModelAdmin):
    list_display = ("country", "stage", "legal_status", "privacy_status", "tax_status", "payments_status")
    list_filter = ("stage", "legal_status", "privacy_status", "tax_status", "payments_status")
    search_fields = ("country__name", "country__code")
    readonly_fields = ("reviewed_by", "reviewed_at", "created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        obj.reviewed_by = request.user
        obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(TaxRule)
class TaxRuleAdmin(admin.ModelAdmin):
    list_display = ("country", "code", "tax_type", "rate", "effective_from", "status")
    list_filter = ("country", "tax_type", "status", "is_inclusive")
    search_fields = ("country__name", "code", "name")
    readonly_fields = ("created_by", "approved_by", "approved_at", "created_at")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
            obj.status = TaxRule.Status.DRAFT
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return False
