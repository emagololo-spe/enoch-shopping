from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0022_manual_assessment_delivery_leg"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="orderdeliveryleg",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(quote__isnull=False, manual_assessment__isnull=True)
                    | models.Q(quote__isnull=True, manual_assessment__isnull=False)
                ),
                name="ship_delivery_leg_one_source",
            ),
        ),
    ]
