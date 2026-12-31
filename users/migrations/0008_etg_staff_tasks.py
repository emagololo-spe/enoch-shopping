import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0007_etg_invitation_attempts"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ETGStaffTask",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("description", models.TextField(blank=True, max_length=3000)),
                ("division", models.CharField(max_length=40)),
                ("status", models.CharField(choices=[("todo", "To do"), ("in_progress", "In progress"), ("blocked", "Blocked"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="todo", max_length=20)),
                ("priority", models.CharField(choices=[("low", "Low"), ("normal", "Normal"), ("high", "High"), ("urgent", "Urgent")], default="normal", max_length=10)),
                ("due_date", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("assigned_to", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_tasks_assigned", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_tasks_created", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("due_date", "-created_at", "-pk"),
                "indexes": [
                    models.Index(fields=["division", "status"], name="etg_task_div_status_idx"),
                    models.Index(fields=["assigned_to", "status"], name="etg_task_user_status_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="ETGStaffTaskEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=30)),
                ("previous_status", models.CharField(blank=True, max_length=20)),
                ("new_status", models.CharField(blank=True, max_length=20)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_task_events", to=settings.AUTH_USER_MODEL)),
                ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="users.etgstafftask")),
            ],
            options={"ordering": ("occurred_at", "pk")},
        ),
    ]
