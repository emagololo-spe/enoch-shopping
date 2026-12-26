from django.contrib import admin

from .models import NewsAnnouncement, Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "notification_type", "is_read", "created_at")
    list_filter = ("notification_type", "is_read", "created_at")
    search_fields = ("title", "message", "user__username", "user__email")
    readonly_fields = ("created_at",)


@admin.register(NewsAnnouncement)
class NewsAnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "is_published", "published_at", "created_by")
    list_filter = ("category", "is_published", "published_at")
    search_fields = ("title", "summary", "body")
    readonly_fields = ("created_at", "updated_at", "created_by")
    fieldsets = (
        ("Announcement", {"fields": ("title", "summary", "body", "category")}),
        ("Publication", {"fields": ("is_published", "published_at", "created_by")}),
        ("Record", {"fields": ("created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        if not obj.pk and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
