from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0011_seller_case_reviews"),
    ]

    operations = [
        migrations.AddField(
            model_name="sellercasereviewevent",
            name="findings_snapshot",
            field=models.CharField(blank=True, max_length=3000),
        ),
        migrations.AddField(
            model_name="sellercasereviewevent",
            name="recommendation_snapshot",
            field=models.CharField(
                blank=True,
                choices=[
                    ("verify", "Recommend verification"),
                    ("maintain", "Recommend maintaining current status"),
                    ("suspend", "Recommend suspension"),
                    ("reassess", "Recommend further assessment"),
                ],
                max_length=20,
            ),
        ),
    ]
