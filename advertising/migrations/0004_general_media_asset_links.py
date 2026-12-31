import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("advertising", "0003_unique_paid_reference"),
        ("integrations", "0015_general_media_access_audit"),
    ]

    operations = [
        migrations.AddField(
            model_name="videoad",
            name="video_media_asset",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="advertising_video_file", to="integrations.generalmediaasset",
            ),
        ),
        migrations.AddField(
            model_name="videoad",
            name="thumbnail_media_asset",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="advertising_video_thumbnail", to="integrations.generalmediaasset",
            ),
        ),
        migrations.AddField(
            model_name="banner",
            name="media_asset",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="advertising_banner", to="integrations.generalmediaasset",
            ),
        ),
        migrations.AddField(
            model_name="sponsorship",
            name="logo_media_asset",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="advertising_sponsorship_logo", to="integrations.generalmediaasset",
            ),
        ),
    ]
