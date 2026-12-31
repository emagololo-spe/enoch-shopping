from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="AIProviderConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(default="ETG AI provider", max_length=80)),
                ("model_name", models.CharField(blank=True, max_length=120)),
                ("api_base_url", models.URLField(blank=True)),
                ("credential_reference", models.CharField(blank=True, help_text="Environment variable or secrets-manager key name only. Never enter the secret value.", max_length=120)),
                ("status", models.CharField(choices=[("not_configured", "Not configured"), ("credentials_pending", "Credentials pending"), ("ready_for_adapter", "Ready for adapter")], default="not_configured", max_length=24)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="etg_ai_provider_updates", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="Conversation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("division", models.CharField(choices=[("general", "ETG General"), ("business_os", "Business OS"), ("marketplace", "Enock Shopping Center"), ("finance", "Finance and Commission Exchange"), ("ai", "AI and Automation"), ("education", "Education and Digital Learning"), ("advertising", "Advertising and Marketing"), ("media", "ETG TV, Music and Entertainment"), ("logistics", "Logistics and Transport"), ("internet", "Internet and Infrastructure"), ("hardware", "Hardware and Innovation"), ("trade", "International Trade and Partnerships"), ("health_agri_energy", "HealthTech, Agriculture and Energy"), ("cybersecurity", "Cybersecurity and Digital Trust"), ("futurelab", "Research and FutureLab")], db_index=True, default="general", max_length=32)),
                ("title", models.CharField(default="New conversation", max_length=120)),
                ("is_archived", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="etg_ai_conversations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-updated_at", "-pk")},
        ),
        migrations.CreateModel(
            name="Message",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("user", "User"), ("assistant", "Assistant")], max_length=12)),
                ("content", models.TextField(max_length=8000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="ai_assistant.conversation")),
            ],
            options={"ordering": ("created_at", "pk")},
        ),
        migrations.AddIndex(model_name="conversation", index=models.Index(fields=["owner", "is_archived", "-updated_at"], name="etg_ai_owner_recent")),
        migrations.AddIndex(model_name="message", index=models.Index(fields=["conversation", "created_at"], name="etg_ai_msg_time")),
    ]
