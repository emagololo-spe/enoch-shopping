# Append-only audit for authenticated retrieval of released general media.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0014_general_media_moderation_audit"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="GeneralMediaAccessEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("delivery_method", models.CharField(default="authenticated_stream", max_length=32)),
                ("accessed_at", models.DateTimeField(auto_now_add=True)),
                ("accessed_by", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="general_media_access_events", to=settings.AUTH_USER_MODEL,
                )),
                ("asset", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="access_events", to="integrations.generalmediaasset",
                )),
            ],
            options={"ordering": ("-accessed_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="generalmediaaccessevent",
            index=models.Index(fields=["asset", "accessed_at"], name="general_media_access_idx"),
        ),
    ]
