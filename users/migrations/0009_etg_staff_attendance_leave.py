import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0008_etg_staff_tasks"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ETGStaffAttendance",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("work_date", models.DateField()),
                ("checked_in_at", models.DateTimeField()),
                ("checked_out_at", models.DateTimeField(blank=True, null=True)),
                ("staff_note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("staff_member", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_attendance_records", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-work_date", "-checked_in_at"),
                "indexes": [models.Index(fields=["work_date", "staff_member"], name="etg_att_date_user_idx")],
                "constraints": [models.UniqueConstraint(fields=("staff_member", "work_date"), name="etg_one_attendance_per_day")],
            },
        ),
        migrations.CreateModel(
            name="ETGStaffLeaveRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("start_date", models.DateField()),
                ("end_date", models.DateField()),
                ("reason", models.CharField(max_length=1500)),
                ("status", models.CharField(choices=[("pending", "Pending review"), ("approved", "Approved"), ("rejected", "Rejected"), ("withdrawn", "Withdrawn")], default="pending", max_length=12)),
                ("submitted_at", models.DateTimeField(auto_now_add=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.CharField(blank=True, max_length=1000)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="etg_leave_reviews", to=settings.AUTH_USER_MODEL)),
                ("staff_member", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_leave_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-submitted_at",),
                "indexes": [
                    models.Index(fields=["status", "start_date"], name="etg_leave_status_start_idx"),
                    models.Index(fields=["staff_member", "start_date"], name="etg_leave_user_start_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="ETGStaffLeaveEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=20)),
                ("previous_status", models.CharField(blank=True, max_length=12)),
                ("new_status", models.CharField(max_length=12)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_leave_events", to=settings.AUTH_USER_MODEL)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="users.etgstaffleaverequest")),
            ],
            options={"ordering": ("occurred_at", "pk")},
        ),
    ]
