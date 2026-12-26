from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("localization", "0004_currencyrate_metadata"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="currencyrate",
            options={"ordering": ["base", "quote", "-effective_at", "-updated_at"]},
        ),
    ]
