from django.contrib import admin
from django.utils import timezone
from .models import Country, CurrencyRate, CountryMarketProfile


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "currency", "language", "active")
    search_fields = ("name", "code")


@admin.register(CurrencyRate)
class CurrencyRateAdmin(admin.ModelAdmin):
    list_display = ("base", "quote", "rate", "updated_at")
    list_filter = ("base", "quote")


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
