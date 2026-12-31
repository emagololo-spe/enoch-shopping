import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0010_journalentry_is_closing_entry"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EmployeePaymentProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("method", models.CharField(choices=[("mtn_momo", "MTN Mobile Money"), ("airtel_money", "Airtel Money"), ("bank", "Bank transfer")], max_length=20)),
                ("masked_destination", models.CharField(help_text="Masked display only, e.g. +256 7XX XXX 123 or bank ••••1234.", max_length=80)),
                ("provider_recipient_reference", models.CharField(blank=True, help_text="Opaque recipient ID returned by a verified payout provider; never a PIN or account secret.", max_length=180)),
                ("is_verified", models.BooleanField(default=False)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="etg_payment_profile", to=settings.AUTH_USER_MODEL)),
                ("verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="verified_etg_payment_profiles", to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [models.UniqueConstraint(condition=models.Q(("is_verified", True), models.Q(("provider_recipient_reference", ""), _negated=True)), fields=("provider_recipient_reference",), name="etg_verified_recipient_ref_unique")]},
        ),
        migrations.CreateModel(
            name="StaffCompensation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("base_salary", models.DecimalField(decimal_places=2, max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0.01"))])),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("frequency", models.CharField(choices=[("monthly", "Monthly")], default="monthly", max_length=12)),
                ("effective_from", models.DateField()),
                ("is_active", models.BooleanField(default=True)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_etg_compensation", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_etg_compensation", to=settings.AUTH_USER_MODEL)),
                ("employee", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_compensation", to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [models.UniqueConstraint(condition=models.Q(("is_active", True)), fields=("employee",), name="etg_one_active_compensation_per_staff")]},
        ),
        migrations.CreateModel(
            name="PayrollRun",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("period_start", models.DateField()),
                ("period_end", models.DateField()),
                ("pay_date", models.DateField()),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("total_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=16)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("approved", "Approved"), ("processing", "Processing"), ("paid", "Paid"), ("cancelled", "Cancelled")], default="draft", max_length=12)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_etg_payroll_runs", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_etg_payroll_runs", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-period_start", "-created_at"],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("period_end__gte", models.F("period_start"))), name="etg_payroll_valid_period"),
                    models.CheckConstraint(condition=models.Q(("total_amount__gte", 0)), name="etg_payroll_total_nonnegative"),
                    models.UniqueConstraint(fields=("period_start", "period_end", "currency"), name="etg_payroll_period_currency_unique"),
                ],
            },
        ),
        migrations.CreateModel(
            name="PayrollLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("gross_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("deductions", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("net_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("currency", models.CharField(default="UGX", max_length=3)),
                ("status", models.CharField(choices=[("pending", "Awaiting payment"), ("paid", "Paid")], default="pending", max_length=10)),
                ("payment_reference", models.CharField(blank=True, max_length=180)),
                ("evidence_reference", models.CharField(blank=True, max_length=180)),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("employee", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="etg_payroll_lines", to=settings.AUTH_USER_MODEL)),
                ("paid_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="settled_etg_payroll_lines", to=settings.AUTH_USER_MODEL)),
                ("run", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="lines", to="group_finance.payrollrun")),
            ],
            options={
                "ordering": ["employee__username"],
                "constraints": [
                    models.UniqueConstraint(fields=("run", "employee"), name="etg_payroll_one_line_per_staff"),
                    models.CheckConstraint(condition=models.Q(("gross_amount__gt", 0)), name="etg_payroll_gross_positive"),
                    models.CheckConstraint(condition=models.Q(("deductions__gte", 0)), name="etg_payroll_deductions_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("net_amount__gte", 0)), name="etg_payroll_net_nonnegative"),
                    models.UniqueConstraint(condition=models.Q(("payment_reference", ""), _negated=True), fields=("payment_reference",), name="etg_payroll_payment_ref_unique"),
                ],
            },
        ),
        migrations.CreateModel(
            name="PayrollEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=40)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("run", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="group_finance.payrollrun")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
