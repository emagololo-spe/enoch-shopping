from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("group_finance", "0011_staff_payroll"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="employeepaymentprofile",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("is_verified", True),
                    models.Q(("provider_recipient_reference", ""), _negated=True),
                ),
                fields=("provider_recipient_reference",),
                name="etg_verified_recipient_ref_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="payrollline",
            constraint=models.UniqueConstraint(
                condition=models.Q(("payment_reference", ""), _negated=True),
                fields=("payment_reference",),
                name="etg_payroll_payment_ref_unique",
            ),
        ),
    ]
