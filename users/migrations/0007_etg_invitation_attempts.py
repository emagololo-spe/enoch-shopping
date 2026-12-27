from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0006_etg_staff_invitations"),
    ]

    operations = [
        migrations.CreateModel(
            name="ETGInvitationAttempt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("remote_hash", models.CharField(db_index=True, max_length=64)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.AddIndex(
            model_name="etginvitationattempt",
            index=models.Index(fields=["remote_hash", "occurred_at"], name="etg_inv_try_ip_time_idx"),
        ),
    ]
