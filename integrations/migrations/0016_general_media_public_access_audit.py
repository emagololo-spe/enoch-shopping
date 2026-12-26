# Append-only audit for anonymous public advertising-media delivery.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0015_general_media_access_audit"),
    ]

    operations = [
        migrations.CreateModel(
            name="GeneralMediaPublicAccessEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("creative_type", models.CharField(max_length=24)),
                ("creative_id", models.PositiveBigIntegerField()),
                ("slot", models.CharField(max_length=24)),
                ("delivered_at", models.DateTimeField(auto_now_add=True)),
                ("asset", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="public_access_events",
                    to="integrations.generalmediaasset",
                )),
            ],
            options={"ordering": ("-delivered_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="generalmediapublicaccessevent",
            index=models.Index(
                fields=["asset", "delivered_at"],
                name="general_media_public_idx",
            ),
        ),
    ]
