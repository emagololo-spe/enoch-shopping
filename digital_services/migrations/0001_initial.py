import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="ServiceOffering",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160)),
                ("slug", models.SlugField(max_length=180, unique=True)),
                ("category", models.CharField(default="Digital solutions", max_length=80)),
                ("summary", models.CharField(max_length=280)),
                ("description", models.TextField(blank=True)),
                ("starting_price", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("is_active", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["category", "title"]},
        ),
        migrations.AddIndex(
            model_name="serviceoffering",
            index=models.Index(fields=["is_active", "category"], name="dservices_active_cat_idx"),
        ),
        migrations.CreateModel(
            name="ServiceRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("project_title", models.CharField(max_length=160)),
                ("requirements", models.TextField(max_length=4000)),
                ("contact_email", models.EmailField(blank=True, max_length=254)),
                ("contact_phone", models.CharField(blank=True, max_length=32)),
                ("status", models.CharField(choices=[("submitted", "Submitted"), ("reviewing", "Under review"), ("quoted", "Quote prepared"), ("accepted", "Accepted"), ("in_progress", "In progress"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="submitted", max_length=20)),
                ("staff_note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="digital_service_requests", to=settings.AUTH_USER_MODEL)),
                ("offering", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="requests", to="digital_services.serviceoffering")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="servicerequest",
            index=models.Index(fields=["customer", "status"], name="dservices_customer_status_idx"),
        ),
    ]
