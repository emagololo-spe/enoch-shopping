from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed_providers(apps, schema_editor):
    Provider = apps.get_model("integrations", "IntegrationProvider")
    Connection = apps.get_model("integrations", "IntegrationConnection")
    rows = [
        ("Google Workspace", "google-workspace", "productivity", "Google identity, email, calendar and cloud collaboration.", "https://workspace.google.com/", "https://developers.google.com/workspace"),
        ("Microsoft 365", "microsoft-365", "productivity", "Microsoft identity, email, files and collaboration.", "https://www.microsoft.com/microsoft-365", "https://learn.microsoft.com/"),
        ("WhatsApp Business", "whatsapp-business", "messaging", "Business messaging and customer conversations.", "https://business.whatsapp.com/", "https://developers.facebook.com/docs/whatsapp/"),
        ("Telegram", "telegram", "messaging", "Bot and messaging platform integrations.", "https://telegram.org/", "https://core.telegram.org/bots/api"),
        ("Meta", "meta", "social", "Meta platform services and business integrations.", "https://www.meta.com/", "https://developers.facebook.com/"),
        ("Instagram", "instagram", "social", "Instagram professional account integrations.", "https://www.instagram.com/", "https://developers.facebook.com/docs/instagram-platform/"),
        ("X", "x", "social", "X platform publishing and account integrations.", "https://x.com/", "https://developer.x.com/en/docs"),
        ("GitHub", "github", "developer", "Repository, issue and developer workflow integrations.", "https://github.com/", "https://docs.github.com/en/rest"),
        ("Zoom", "zoom", "meetings", "Video meeting and webinar integrations.", "https://zoom.us/", "https://developers.zoom.us/docs/api/"),
        ("Shopify", "shopify", "commerce", "Commerce catalogue and order integrations.", "https://www.shopify.com/", "https://shopify.dev/docs/api"),
        ("WooCommerce", "woocommerce", "commerce", "WordPress commerce integrations.", "https://woocommerce.com/", "https://developer.woocommerce.com/"),
        ("Salesforce", "salesforce", "productivity", "Customer relationship management integrations.", "https://www.salesforce.com/", "https://developer.salesforce.com/docs/"),
    ]
    for name, slug, category, description, website, docs in rows:
        provider, _ = Provider.objects.get_or_create(slug=slug, defaults={
            "name": name, "category": category, "description": description,
            "website_url": website, "documentation_url": docs, "is_listed": True,
            "is_enabled": False,
        })
        Connection.objects.get_or_create(provider=provider, defaults={"status": "available"})


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="IntegrationProvider",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
                ("slug", models.SlugField(max_length=110, unique=True)),
                ("category", models.CharField(choices=[("social", "Social platforms"), ("messaging", "Messaging"), ("productivity", "Productivity and cloud"), ("developer", "Developer tools"), ("commerce", "Commerce platforms"), ("meetings", "Meetings and collaboration"), ("payments", "Payments"), ("logistics", "Logistics"), ("other", "Other")], max_length=20)),
                ("description", models.CharField(blank=True, max_length=240)),
                ("website_url", models.URLField(blank=True)),
                ("documentation_url", models.URLField(blank=True)),
                ("is_listed", models.BooleanField(default=True)),
                ("is_enabled", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ("category", "name")},
        ),
        migrations.CreateModel(
            name="IntegrationConnection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("planned", "Planned"), ("available", "Available to configure"), ("credentials_pending", "Credentials pending"), ("disconnected", "Disconnected"), ("connected", "Connected and verified"), ("error", "Needs attention")], default="planned", max_length=24)),
                ("credential_reference", models.CharField(blank=True, help_text="Environment-variable or secrets-manager key name only. Never paste a secret here.", max_length=120)),
                ("configuration_note", models.CharField(blank=True, max_length=500)),
                ("last_verified_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("provider", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="connection", to="integrations.integrationprovider")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="updated_integrations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("provider__category", "provider__name")},
        ),
        migrations.RunPython(seed_providers, migrations.RunPython.noop),
    ]
