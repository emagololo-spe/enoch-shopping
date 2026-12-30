from datetime import timedelta

from django.db import migrations, models


def backfill_response_deadlines(apps, schema_editor):
    RefundDispute = apps.get_model("orders", "RefundDispute")
    for dispute in RefundDispute.objects.filter(response_due_at__isnull=True).iterator():
        dispute.response_due_at = dispute.created_at + timedelta(hours=72)
        dispute.save(update_fields=["response_due_at"])


class Migration(migrations.Migration):
    dependencies = [("orders", "0009_refund_disputes")]

    operations = [
        migrations.AddField(
            model_name="refunddispute",
            name="response_due_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.RunPython(backfill_response_deadlines, migrations.RunPython.noop),
    ]
