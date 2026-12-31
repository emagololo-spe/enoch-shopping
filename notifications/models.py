from django.conf import settings
from django.db import models


class Notification(models.Model):
    NOTIFICATION_TYPES = [
        ('system', 'System'),
        ('shipment', 'Shipment'),
        ('order', 'Order'),
        ('message', 'Message'),
        ('account', 'Account'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=180)
    message = models.TextField()
    kind = models.CharField(max_length=50, default='system')
    notification_type = models.CharField(max_length=50, choices=NOTIFICATION_TYPES, default='system')
    related_id = models.IntegerField(null=True, blank=True)
    related_type = models.CharField(max_length=50, blank=True)
    is_read = models.BooleanField(default=False)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['user', 'is_read']),
        ]

    def __str__(self):
        return f"{self.title} - {self.user.username}"


class NewsAnnouncement(models.Model):
    """Staff-authored ETG news; only explicitly published items are public."""
    class Category(models.TextChoices):
        COMPANY = "company", "Company update"
        PRODUCT = "product", "Product release"
        EDUCATION = "education", "Education"
        COMMUNITY = "community", "Community"

    title = models.CharField(max_length=180)
    summary = models.CharField(max_length=320)
    body = models.TextField()
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.COMPANY)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_etg_announcements",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [models.Index(fields=["is_published", "-published_at"], name="etg_news_pub_date_idx")]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.is_published and not self.published_at:
            raise ValidationError("A published announcement requires a publication date.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title
