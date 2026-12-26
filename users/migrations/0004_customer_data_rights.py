from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0003_user_contact_verification"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CustomerDataRightsRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_type", models.CharField(choices=[("access", "Access my personal data"), ("portability", "Receive a portable copy of my data"), ("correction", "Correct inaccurate data"), ("deletion", "Request account/data deletion"), ("restriction", "Restrict or object to a use of my data"), ("privacy_concern", "Report a privacy concern")], max_length=20)),
                ("description", models.TextField(max_length=3000)),
                ("affected_data", models.CharField(blank=True, max_length=500)),
                ("status", models.CharField(choices=[("received", "Received"), ("reviewing", "Under review"), ("needs_information", "More information required"), ("approved", "Approved for controlled processing"), ("rejected", "Not approved"), ("completed", "Completed"), ("withdrawn", "Withdrawn by customer")], default="received", max_length=20)),
                ("staff_note", models.TextField(blank=True, max_length=3000)),
                ("received_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_data_rights_requests", to=settings.AUTH_USER_MODEL)),
                ("requester", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="data_rights_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-received_at",)},
        ),
        migrations.AddIndex(
            model_name="customerdatarightsrequest",
            index=models.Index(fields=["status", "received_at"], name="data_rights_status_idx"),
        ),
        migrations.AddIndex(
            model_name="customerdatarightsrequest",
            index=models.Index(fields=["requester", "received_at"], name="data_rights_user_idx"),
        ),
        migrations.CreateModel(
            name="CustomerDataRightsEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("previous_status", models.CharField(blank=True, max_length=20)),
                ("new_status", models.CharField(choices=[("received", "Received"), ("reviewing", "Under review"), ("needs_information", "More information required"), ("approved", "Approved for controlled processing"), ("rejected", "Not approved"), ("completed", "Completed"), ("withdrawn", "Withdrawn by customer")], max_length=20)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="data_rights_actions", to=settings.AUTH_USER_MODEL)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="users.customerdatarightsrequest")),
            ],
            options={"ordering": ("occurred_at", "pk")},
        ),
    ]
