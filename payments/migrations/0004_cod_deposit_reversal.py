from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0003_cod_cash_reconciliation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="coddeposit",
            name="status",
            field=models.CharField(
                choices=[
                    ("recorded", "Recorded and available"),
                    ("reversed", "Reversed; unavailable for allocation"),
                ],
                default="recorded",
                max_length=16,
            ),
        ),
        migrations.CreateModel(
            name="CODDepositEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=24)),
                ("note", models.CharField(max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="cod_deposit_events",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("deposit", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="events",
                    to="payments.coddeposit",
                )),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
