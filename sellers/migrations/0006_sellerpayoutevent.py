import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sellers", "0005_sellerpayout_refund_reconciliation_reference"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerPayoutEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("requested", "Requested"), ("status_changed", "Status changed")], max_length=20)),
                ("previous_status", models.CharField(blank=True, max_length=12)),
                ("new_status", models.CharField(max_length=12)),
                ("note", models.CharField(blank=True, help_text="Operational note only. Do not include account credentials or full payment details.", max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seller_payout_events", to=settings.AUTH_USER_MODEL)),
                ("payout", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="sellers.sellerpayout")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
