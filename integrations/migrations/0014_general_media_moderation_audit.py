# General-media moderation audit and reviewer metadata.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0013_general_media_quarantine"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="generalmediaasset",
            name="moderation_reviewed_by",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="reviewed_etg_media_assets", to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="generalmediaasset",
            name="moderation_reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="generalmediaasset",
            name="moderation_note",
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.CreateModel(
            name="GeneralMediaModerationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("approved", "Approved for release"), ("rejected", "Rejected"), ("released", "Released from quarantine")], max_length=16)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_media_moderation_events", to=settings.AUTH_USER_MODEL)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="moderation_events", to="integrations.generalmediaasset")),
            ],
            options={"ordering": ("-created_at", "-pk")},
        ),
    ]
