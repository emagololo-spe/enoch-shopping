import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0002_paymentevent"),
        ("shipping", "0024_courier_earning_ledger"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CODCashDeclaration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("declared_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("currency", models.CharField(max_length=10)),
                ("expected_order_total", models.DecimalField(decimal_places=2, max_digits=14)),
                ("expected_currency", models.CharField(max_length=10)),
                ("collected_at", models.DateTimeField()),
                ("evidence_reference", models.CharField(max_length=240)),
                ("submitted_at", models.DateTimeField(auto_now_add=True)),
                ("courier", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cod_cash_declarations", to=settings.AUTH_USER_MODEL)),
                ("order", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="cod_cash_declaration", to="orders.order")),
                ("shipment", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="cod_cash_declaration", to="shipping.shipment")),
            ],
            options={"ordering": ["-submitted_at", "-pk"]},
        ),
        migrations.CreateModel(
            name="CODDeposit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("provider", models.CharField(max_length=40)),
                ("provider_reference", models.CharField(max_length=160, unique=True)),
                ("destination_code", models.CharField(max_length=64)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("currency", models.CharField(max_length=10)),
                ("deposited_at", models.DateTimeField()),
                ("statement_evidence_reference", models.CharField(max_length=240)),
                ("recorded_at", models.DateTimeField(auto_now_add=True)),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="recorded_cod_deposits", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-deposited_at", "-pk"]},
        ),
        migrations.CreateModel(
            name="CODReconciliation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("matched_amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("currency", models.CharField(max_length=10)),
                ("status", models.CharField(choices=[("pending", "Awaiting independent Finance approval"), ("approved", "Approved and payment confirmed"), ("rejected", "Rejected")], default="pending", max_length=16)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_cod_reconciliations", to=settings.AUTH_USER_MODEL)),
                ("declaration", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="reconciliation", to="payments.codcashdeclaration")),
                ("deposit", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="reconciliation", to="payments.coddeposit")),
                ("payment", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="cod_reconciliation", to="payments.payment")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_cod_reconciliations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.CreateModel(
            name="CODReconciliationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=32)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="cod_reconciliation_events", to=settings.AUTH_USER_MODEL)),
                ("reconciliation", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="payments.codreconciliation")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.AddConstraint(
            model_name="codcashdeclaration",
            constraint=models.CheckConstraint(condition=models.Q(("declared_amount__gt", 0)), name="cod_decl_amount_positive"),
        ),
        migrations.AddConstraint(
            model_name="codcashdeclaration",
            constraint=models.CheckConstraint(condition=models.Q(("expected_order_total__gt", 0)), name="cod_decl_expected_positive"),
        ),
        migrations.AddConstraint(
            model_name="coddeposit",
            constraint=models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="cod_deposit_amount_positive"),
        ),
        migrations.AddConstraint(
            model_name="codreconciliation",
            constraint=models.CheckConstraint(condition=models.Q(("matched_amount__gt", 0)), name="cod_recon_amount_positive"),
        ),
        migrations.AddConstraint(
            model_name="codreconciliation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("status", "pending"), ("approved_by__isnull", True), ("approved_at__isnull", True), ("payment__isnull", True))
                    | models.Q(("status", "approved"), ("approved_by__isnull", False), ("approved_at__isnull", False), ("payment__isnull", False))
                    | models.Q(("status", "rejected"), ("approved_by__isnull", False), ("approved_at__isnull", False), ("payment__isnull", True))
                ),
                name="cod_recon_decision_state_valid",
            ),
        ),
    ]
