import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0011_etg_access_control_events"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="etgaccesscontrolevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("hr_admin_granted", "HR administrator appointed"),
                    ("hr_admin_revoked", "HR administrator removed"),
                    ("division_granted", "Division access granted"),
                    ("division_revoked", "Division access revoked"),
                    ("product_owner_granted", "Product owner appointed"),
                    ("product_owner_revoked", "Product owner appointment revoked"),
                ],
                max_length=32,
            ),
        ),
        migrations.CreateModel(
            name="ETGProductOwnerAppointment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_slug", models.SlugField(max_length=80)),
                ("appointed_at", models.DateTimeField(auto_now_add=True)),
                ("is_active", models.BooleanField(default=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("appointed_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_product_appointments_made", to=settings.AUTH_USER_MODEL)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_product_owner_appointments", to=settings.AUTH_USER_MODEL)),
                ("revoked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="etg_product_appointments_revoked", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("product_slug", "-appointed_at", "-pk")},
        ),
        migrations.AddConstraint(
            model_name="etgproductownerappointment",
            constraint=models.UniqueConstraint(condition=models.Q(("is_active", True)), fields=("product_slug",), name="etg_one_active_product_owner"),
        ),
        migrations.AddIndex(
            model_name="etgproductownerappointment",
            index=models.Index(fields=["product_slug", "is_active"], name="etg_prod_owner_active_idx"),
        ),
    ]
