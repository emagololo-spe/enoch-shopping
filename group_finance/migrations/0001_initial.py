import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


def seed_group_finance(apps, schema_editor):
    Division = apps.get_model("group_finance", "BusinessDivision")
    Category = apps.get_model("group_finance", "ExpenseCategory")
    divisions = [
        ("etg-head-office", "ETG Head Office", "Parent-company governance and shared services."),
        ("enock-shopping-center", "Enock Shopping Center", "Marketplace and commerce operations."),
        ("enock-smart-pos", "Enock Smart POS", "Point-of-sale and inventory systems."),
        ("enock-freenet", "Enock FreeNet", "Connectivity, networking and infrastructure."),
        ("enock-digital-marketing", "Enock Digital & Marketing Agency", "Digital services and marketing operations."),
        ("etg-research-development", "ETG Research & Development", "Research, product engineering and innovation."),
    ]
    for code, name, description in divisions:
        Division.objects.get_or_create(code=code, defaults={"name": name, "description": description})
    categories = [
        ("operations", "Operations"),
        ("software-services", "Software & Cloud Services"),
        ("internet-connectivity", "Internet & Connectivity"),
        ("hardware-equipment", "Hardware & Equipment"),
        ("marketing", "Marketing & Customer Acquisition"),
        ("transport-logistics", "Transport & Logistics"),
        ("professional-services", "Professional Services"),
        ("staff-costs", "Staff Costs"),
        ("taxes-licences", "Taxes & Licences"),
        ("utilities", "Utilities"),
        ("other", "Other"),
    ]
    for code, name in categories:
        Category.objects.get_or_create(code=code, defaults={"name": name})


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BusinessDivision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.SlugField(max_length=64, unique=True)),
                ("name", models.CharField(max_length=160, unique=True)),
                ("description", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="ExpenseCategory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.SlugField(max_length=64, unique=True)),
                ("name", models.CharField(max_length=120, unique=True)),
                ("description", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["name"], "verbose_name_plural": "expense categories"},
        ),
        migrations.CreateModel(
            name="Budget",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("period_start", models.DateField()),
                ("period_end", models.DateField()),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0.01"))])),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("approved", "Approved"), ("closed", "Closed")], default="draft", max_length=12)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_etg_budgets", to=settings.AUTH_USER_MODEL)),
                ("category", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="budgets", to="group_finance.expensecategory")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_etg_budgets", to=settings.AUTH_USER_MODEL)),
                ("division", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="budgets", to="group_finance.businessdivision")),
            ],
            options={
                "ordering": ["-period_start", "division__name"],
                "indexes": [models.Index(fields=["division", "status", "currency"], name="etg_budget_div_status_idx")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("period_end__gte", models.F("period_start"))), name="etg_budget_valid_period"),
                    models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="etg_budget_positive_amount"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Expense",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("description", models.TextField()),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0.01"))])),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("expense_date", models.DateField()),
                ("status", models.CharField(choices=[("submitted", "Submitted for review"), ("approved", "Approved for payment"), ("rejected", "Rejected"), ("paid", "Paid")], default="submitted", max_length=12)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.TextField(blank=True)),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("payment_reference", models.CharField(blank=True, max_length=180)),
                ("evidence_reference", models.CharField(blank=True, max_length=180)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("category", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="expenses", to="group_finance.expensecategory")),
                ("division", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="expenses", to="group_finance.businessdivision")),
                ("paid_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="paid_etg_expenses", to=settings.AUTH_USER_MODEL)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_etg_expenses", to=settings.AUTH_USER_MODEL)),
                ("submitted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="submitted_etg_expenses", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-expense_date", "-created_at"],
                "indexes": [
                    models.Index(fields=["division", "status", "expense_date"], name="etg_exp_div_status_date_idx"),
                    models.Index(fields=["currency", "status"], name="etg_exp_currency_status_idx"),
                ],
                "constraints": [models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="etg_expense_positive_amount")],
            },
        ),
        migrations.CreateModel(
            name="FinanceAuditEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("entity_type", models.CharField(max_length=40)),
                ("object_id", models.PositiveBigIntegerField()),
                ("action", models.CharField(max_length=40)),
                ("note", models.TextField(blank=True)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_finance_audit_events", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["entity_type", "object_id", "created_at"], name="etg_fin_audit_entity_idx")],
            },
        ),
        migrations.RunPython(seed_group_finance, migrations.RunPython.noop),
    ]
