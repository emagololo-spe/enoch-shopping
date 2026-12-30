from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0023_integration_health_monitoring"),
    ]

    operations = [
        migrations.CreateModel(
            name="BroadcastStation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=160)),
                ("country", models.CharField(max_length=80)),
                ("language", models.CharField(blank=True, max_length=80)),
                ("media_type", models.CharField(choices=[("tv", "Television"), ("radio", "Radio")], max_length=8)),
                ("website_url", models.URLField(blank=True)),
                ("public_stream_url", models.URLField(blank=True, help_text="Publisher-provided public stream only; never enter private or restricted URLs.")),
                ("is_verified", models.BooleanField(default=False)),
                ("is_listed", models.BooleanField(default=False)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("last_checked_at", models.DateTimeField(blank=True, null=True)),
                ("editorial_note", models.CharField(blank=True, help_text="Internal note; never shown publicly.", max_length=300)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ("country", "media_type", "name"),
                "indexes": [models.Index(fields=["is_listed", "is_verified", "country"], name="broadcast_public_idx")],
            },
        ),
    ]
