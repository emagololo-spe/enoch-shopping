# Generated for ETG editorial announcements.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0002_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="NewsAnnouncement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("summary", models.CharField(max_length=320)),
                ("body", models.TextField()),
                ("category", models.CharField(choices=[("company", "Company update"), ("product", "Product release"), ("education", "Education"), ("community", "Community")], default="company", max_length=16)),
                ("is_published", models.BooleanField(default=False)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_etg_announcements", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-published_at", "-created_at"]},
        ),
        migrations.AddIndex(
            model_name="newsannouncement",
            index=models.Index(fields=["is_published", "-published_at"], name="etg_news_pub_date_idx"),
        ),
    ]
