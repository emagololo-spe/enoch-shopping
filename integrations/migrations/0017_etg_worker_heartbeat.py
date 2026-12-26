# Minimal worker heartbeat registry for operational monitoring.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("integrations", "0016_general_media_public_access_audit")]

    operations = [
        migrations.CreateModel(
            name="ETGWorkerHeartbeat",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("worker_name", models.SlugField(max_length=80)),
                ("instance_id", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("running", "Running"), ("stopping", "Stopping"), ("stopped", "Stopped"), ("error", "Error")], default="running", max_length=12)),
                ("started_at", models.DateTimeField()),
                ("last_seen_at", models.DateTimeField()),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ("worker_name", "-last_seen_at")},
        ),
        migrations.AddConstraint(
            model_name="etgworkerheartbeat",
            constraint=models.UniqueConstraint(fields=("worker_name", "instance_id"), name="etg_worker_instance_uniq"),
        ),
        migrations.AddIndex(
            model_name="etgworkerheartbeat",
            index=models.Index(fields=["worker_name", "last_seen_at"], name="etg_worker_seen_idx"),
        ),
    ]
