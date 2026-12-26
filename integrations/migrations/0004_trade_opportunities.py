from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0003_partner_network"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TradeOpportunity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("kind", models.CharField(choices=[("import", "Import opportunity"), ("export", "Export opportunity"), ("distribution", "Distribution opportunity"), ("investment", "Investment opportunity")], max_length=20)),
                ("product_or_sector", models.CharField(max_length=120)),
                ("origin_country", models.CharField(max_length=80)),
                ("destination_country", models.CharField(max_length=80)),
                ("summary", models.CharField(max_length=360)),
                ("description", models.TextField(max_length=4000)),
                ("quantity_and_terms", models.CharField(blank=True, max_length=240)),
                ("indicative_price", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("currency", models.CharField(default="USD", max_length=3)),
                ("contact_email", models.EmailField(blank=True, help_text="Private; visible only to authorised staff.", max_length=254)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("review", "Under review"), ("published", "Published"), ("closed", "Closed")], default="draft", max_length=16)),
                ("is_public", models.BooleanField(default=False)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("expires_on", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_trade_opportunities", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-published_at", "-created_at")},
        ),
        migrations.AddIndex(
            model_name="tradeopportunity",
            index=models.Index(fields=["status", "is_public", "published_at"], name="trade_public_date_idx"),
        ),
        migrations.CreateModel(
            name="TradeEnquiry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("contact_name", models.CharField(max_length=120)),
                ("email", models.EmailField(max_length=254)),
                ("organisation_name", models.CharField(blank=True, max_length=160)),
                ("country", models.CharField(max_length=80)),
                ("enquiry_type", models.CharField(choices=[("import", "Import opportunity"), ("export", "Export opportunity"), ("distribution", "Distribution opportunity"), ("investment", "Investment opportunity")], max_length=20)),
                ("message", models.TextField(max_length=2000)),
                ("status", models.CharField(choices=[("new", "New"), ("reviewing", "Reviewing"), ("contacted", "Contacted"), ("qualified", "Qualified"), ("declined", "Declined")], default="new", max_length=16)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("opportunity", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="enquiries", to="integrations.tradeopportunity")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_trade_enquiries", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-created_at",)},
        ),
    ]
