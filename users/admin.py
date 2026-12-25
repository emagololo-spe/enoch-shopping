from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, CustomerVerificationCredential, OneTimeCode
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
