from django.db import migrations


def add_infrastructure_providers(apps, schema_editor):
    Provider = apps.get_model("integrations", "IntegrationProvider")
    Connection = apps.get_model("integrations", "IntegrationConnection")
    rows = [
        ("Stripe", "stripe", "payments", "Card and supported digital payment processing.", "https://stripe.com/", "https://docs.stripe.com/api"),
        ("PayPal", "paypal", "payments", "PayPal checkout and payment services.", "https://www.paypal.com/", "https://developer.paypal.com/docs/api/overview/"),
        ("MTN MoMo", "mtn-momo", "payments", "Mobile money collection and disbursement APIs.", "https://momodeveloper.mtn.com/", "https://momodeveloper.mtn.com/api-documentation"),
        ("Airtel Money", "airtel-money", "payments", "Airtel Money merchant and collection integrations.", "https://www.airtel.africa/", "https://developers.airtel.africa/"),
        ("Amazon Web Services", "amazon-web-services", "productivity", "Cloud infrastructure and managed service integrations.", "https://aws.amazon.com/", "https://docs.aws.amazon.com/"),
        ("Render", "render", "productivity", "Application hosting, deployment and infrastructure APIs.", "https://render.com/", "https://render.com/docs"),
        ("SendGrid", "sendgrid", "messaging", "Transactional email delivery integration.", "https://sendgrid.com/", "https://www.twilio.com/docs/sendgrid"),
        ("Twilio", "twilio", "messaging", "Programmable messaging and communications APIs.", "https://www.twilio.com/", "https://www.twilio.com/docs"),
        ("DHL Express", "dhl-express", "logistics", "Shipment and tracking service integrations.", "https://www.dhl.com/", "https://developer.dhl.com/"),
    ]
    for name, slug, category, description, website, docs in rows:
        provider, _ = Provider.objects.get_or_create(slug=slug, defaults={
            "name": name, "category": category, "description": description,
            "website_url": website, "documentation_url": docs, "is_listed": True,
            "is_enabled": False,
        })
        Connection.objects.get_or_create(provider=provider, defaults={"status": "available"})


class Migration(migrations.Migration):
    dependencies = [("integrations", "0001_initial")]
    operations = [migrations.RunPython(add_infrastructure_providers, migrations.RunPython.noop)]
