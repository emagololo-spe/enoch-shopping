from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0023_integration_health_monitoring"),
    ]

    operations = [
        migrations.AlterField(
            model_name="generalmediaasset",
            name="asset_type",
            field=models.CharField(
                choices=[
                    ("ad_banner", "Advertising banner"),
                    ("ad_video", "Advertising video"),
                    ("ad_thumbnail", "Advertising thumbnail"),
                    ("sponsor_logo", "Sponsorship logo"),
                    ("product_image", "Product image"),
                    ("profile_image", "Profile image"),
                    ("seller_evidence", "Private seller case evidence"),
                    ("other", "Other approved media"),
                ],
                max_length=32,
            ),
        ),
    ]
