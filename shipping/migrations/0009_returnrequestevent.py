from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ("shipping", "0008_return_collection_inspection"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReturnRequestEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_status", models.CharField(blank=True, max_length=20)),
                ("to_status", models.CharField(choices=[("requested", "Requested"), ("approved", "Approved"), ("rejected", "Rejected"), ("collected", "Collected from customer"), ("received", "Received and inspected"), ("refunded", "Refunded (legacy; use finance refund workflow)")], max_length=20)),
                ("action", models.CharField(max_length=40)),
                ("note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="return_request_events", to=settings.AUTH_USER_MODEL)),
                ("return_request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="shipping.returnrequest")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
