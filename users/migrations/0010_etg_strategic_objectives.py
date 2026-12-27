import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0009_etg_staff_attendance_leave"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ETGStrategicObjective",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("description", models.TextField(blank=True, max_length=3000)),
                ("division", models.CharField(max_length=40)),
                ("target_date", models.DateField(blank=True, null=True)),
                ("status", models.CharField(choices=[("planned", "Planned"), ("active", "Active"), ("at_risk", "At risk"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="planned", max_length=12)),
                ("progress_percent", models.PositiveSmallIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_objectives_created", to=settings.AUTH_USER_MODEL)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_objectives_owned", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("target_date", "-updated_at", "-pk")},
        ),
        migrations.CreateModel(
            name="ETGStrategicObjectiveEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=24)),
                ("previous_progress", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("new_progress", models.PositiveSmallIntegerField()),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_objective_events", to=settings.AUTH_USER_MODEL)),
                ("objective", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="users.etgstrategicobjective")),
            ],
            options={"ordering": ("occurred_at", "pk")},
        ),
        migrations.AddIndex(
            model_name="etgstrategicobjective",
            index=models.Index(fields=["division", "status"], name="etg_obj_div_status_idx"),
        ),
        migrations.AddIndex(
            model_name="etgstrategicobjective",
            index=models.Index(fields=["owner", "status"], name="etg_obj_owner_status_idx"),
        ),
        migrations.AddConstraint(
            model_name="etgstrategicobjective",
            constraint=models.CheckConstraint(
                condition=models.Q(progress_percent__gte=0, progress_percent__lte=100),
                name="etg_objective_progress_0_100",
            ),
        ),
    ]
