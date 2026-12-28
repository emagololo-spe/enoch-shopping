import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_legacy_allocations(apps, schema_editor):
    Reconciliation = apps.get_model("payments", "CODReconciliation")
    Allocation = apps.get_model("payments", "CODDepositAllocation")
    for item in Reconciliation.objects.select_related("deposit", "recorded_by", "approved_by").iterator():
        status = "approved" if item.status == "approved" else ("rejected" if item.status == "rejected" else "pending")
        Allocation.objects.create(
            reconciliation_id=item.pk,
            deposit_id=item.deposit_id,
            amount=item.matched_amount,
            currency=item.currency,
            status=status,
            created_by_id=item.recorded_by_id,
            approved_by_id=item.approved_by_id if status in {"approved", "rejected"} else None,
            approved_at=item.approved_at if status in {"approved", "rejected"} else None,
            decision_note=item.decision_note,
            provider_reference_snapshot=item.deposit.provider_reference,
            statement_evidence_snapshot=item.deposit.statement_evidence_reference,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0004_cod_deposit_reversal"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="codreconciliation",
            name="deposit",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="reconciliations",
                to="payments.coddeposit",
            ),
        ),
        migrations.CreateModel(
            name="CODDepositAllocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("currency", models.CharField(max_length=10)),
                ("status", models.CharField(choices=[("pending", "Awaiting independent approval"), ("approved", "Approved allocation"), ("rejected", "Rejected and released")], default="pending", max_length=16)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.CharField(blank=True, max_length=500)),
                ("provider_reference_snapshot", models.CharField(max_length=160)),
                ("statement_evidence_snapshot", models.CharField(max_length=240)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_cod_allocations", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_cod_allocations", to=settings.AUTH_USER_MODEL)),
                ("deposit", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="allocations", to="payments.coddeposit")),
                ("reconciliation", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="allocations", to="payments.codreconciliation")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.AddConstraint(model_name="coddepositallocation", constraint=models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="cod_alloc_amount_positive")),
        migrations.AddConstraint(model_name="coddepositallocation", constraint=models.UniqueConstraint(fields=("reconciliation", "deposit"), name="cod_alloc_recon_deposit_uniq")),
        migrations.AddConstraint(
            model_name="coddepositallocation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("status", "pending"), ("approved_by__isnull", True), ("approved_at__isnull", True))
                    | models.Q(("status", "approved"), ("approved_by__isnull", False), ("approved_at__isnull", False))
                    | models.Q(("status", "rejected"), ("approved_by__isnull", False), ("approved_at__isnull", False))
                ),
                name="cod_alloc_decision_state_valid",
            ),
        ),
        migrations.CreateModel(
            name="CODDepositAllocationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=24)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cod_allocation_events", to=settings.AUTH_USER_MODEL)),
                ("allocation", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="payments.coddepositallocation")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.RunPython(backfill_legacy_allocations, migrations.RunPython.noop),
    ]
