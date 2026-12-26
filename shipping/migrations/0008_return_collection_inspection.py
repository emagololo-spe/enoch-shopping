from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("shipping", "0007_deliveryproof"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="returnrequest",
            name="staff_note",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="returnrequest",
            name="reviewed_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_return_requests", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="returnrequest",
            name="reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="returnrequest",
            name="collected_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="collected_return_requests", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="returnrequest",
            name="collected_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="returnrequest",
            name="received_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="received_return_requests", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="returnrequest",
            name="received_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="returnrequest",
            name="status",
            field=models.CharField(choices=[("requested", "Requested"), ("approved", "Approved"), ("rejected", "Rejected"), ("collected", "Collected from customer"), ("received", "Received and inspected"), ("refunded", "Refunded (legacy; use finance refund workflow)")], default="requested", max_length=20),
        ),
    ]
