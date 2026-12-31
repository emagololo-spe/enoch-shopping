# Rebuild disbursement state constraints using the exact model Q-expression state.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0014_provider_neutral_disbursement"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="disbursementinstruction",
            name="etg_disb_approval_state",
        ),
        migrations.AddConstraint(
            model_name="disbursementinstruction",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(approved_at__isnull=True, approved_by__isnull=True, status="awaiting_approval")
                    | models.Q(approved_at__isnull=False, approved_by__isnull=False, status__in=["approved", "submitted", "unknown", "succeeded", "failed", "cancelled"])
                ),
                name="etg_disb_approval_state",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="disbursementinstruction",
            name="etg_disb_submission_state",
        ),
        migrations.AddConstraint(
            model_name="disbursementinstruction",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(status__in=["awaiting_approval", "approved", "cancelled"], submitted_at__isnull=True, submitted_by__isnull=True)
                    | models.Q(status__in=["submitted", "unknown", "succeeded", "failed"], submitted_at__isnull=False, submitted_by__isnull=False)
                ),
                name="etg_disb_submission_state",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="disbursementinstruction",
            name="etg_disb_success_evidence",
        ),
        migrations.AddConstraint(
            model_name="disbursementinstruction",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(confirmed_at__isnull=False, provider_transaction_reference__gt="", status="succeeded")
                    | (~models.Q(status="succeeded") & models.Q(confirmed_at__isnull=True))
                ),
                name="etg_disb_success_evidence",
            ),
        ),
    ]
