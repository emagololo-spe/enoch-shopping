import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0010_etg_strategic_objectives"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ETGAccessControlEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("hr_admin_granted", "HR administrator appointed"), ("hr_admin_revoked", "HR administrator removed"), ("division_granted", "Division access granted"), ("division_revoked", "Division access revoked")], max_length=32)),
                ("division", models.CharField(blank=True, max_length=40)),
                ("role", models.CharField(blank=True, max_length=20)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_access_changes_made", to=settings.AUTH_USER_MODEL)),
                ("target", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_access_changes_received", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-occurred_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="etgaccesscontrolevent",
            index=models.Index(fields=["target", "occurred_at"], name="etg_access_target_time_idx"),
        ),
        migrations.AddIndex(
            model_name="etgaccesscontrolevent",
            index=models.Index(fields=["action", "occurred_at"], name="etg_access_action_time_idx"),
        ),
    ]
