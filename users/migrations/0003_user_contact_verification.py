from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_customer_verification"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="email_verified",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="user",
            name="phone_verified",
            field=models.BooleanField(default=False),
        ),
    ]
