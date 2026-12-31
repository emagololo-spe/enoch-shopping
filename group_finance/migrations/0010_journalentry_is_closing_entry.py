from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0009_accounting_period"),
    ]

    operations = [
        migrations.AddField(
            model_name="journalentry",
            name="is_closing_entry",
            field=models.BooleanField(default=False),
        ),
    ]
