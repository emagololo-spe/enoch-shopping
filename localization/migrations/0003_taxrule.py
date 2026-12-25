import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("localization", "0002_countrymarketprofile"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxRule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=48)),
                ("name", models.CharField(max_length=160)),
                ("tax_type", models.CharField(choices=[("vat", "Value-added tax"), ("gst", "Goods and services tax"), ("sales", "Sales tax"), ("excise", "Excise"), ("withholding", "Withholding"), ("other", "Other")], max_length=16)),
                ("rate", models.DecimalField(decimal_places=4, max_digits=7)),
                ("is_inclusive", models.BooleanField(default=False)),
                ("applies_to_shipping", models.BooleanField(default=False)),
                ("effective_from", models.DateField()),
                ("effective_until", models.DateField(blank=True, null=True)),
                ("source_reference", models.CharField(max_length=240)),
                ("evidence_reference", models.CharField(max_length=240)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("approved", "Approved"), ("retired", "Retired")], default="draft", max_length=12)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_etg_tax_rules", to=settings.AUTH_USER_MODEL)),
                ("country", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="tax_rules", to="localization.country")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_etg_tax_rules", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["country__name", "code", "-effective_from"],
                "indexes": [models.Index(fields=["country", "status", "effective_from"], name="etg_tax_country_status_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("country", "code", "effective_from"), name="etg_tax_country_code_start_uniq"),
                    models.CheckConstraint(condition=models.Q(("rate__gte", 0), ("rate__lte", 100)), name="etg_tax_rate_0_100"),
                    models.CheckConstraint(condition=models.Q(("effective_until__isnull", True), models.Q(("effective_until__gte", models.F("effective_from"))), _connector="OR"), name="etg_tax_valid_period"),
                ],
            },
        ),
    ]
