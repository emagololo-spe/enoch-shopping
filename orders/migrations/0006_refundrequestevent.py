from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0005_stockreservation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RefundRequestEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_status", models.CharField(blank=True, max_length=16)),
                ("to_status", models.CharField(choices=[("pending", "Pending review"), ("approved", "Approved; awaiting provider refund"), ("rejected", "Rejected"), ("refunded", "Provider-confirmed refund recorded")], max_length=16)),
                ("action", models.CharField(max_length=48)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="refund_request_events", to=settings.AUTH_USER_MODEL)),
                ("refund_request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="orders.refundrequest")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
