from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("commissions", "0005_unique_refund_provider_reference")]

    operations = [
        migrations.RenameIndex(
            model_name="refundadjustment",
            old_name="comm_refund_entry_date_idx",
            new_name="commissions_commiss_cc50f7_idx",
        ),
    ]
