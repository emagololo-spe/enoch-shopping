# Rebuild the check constraint so Django's migration state matches the model.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("shipping", "0019_delivery_cost_allocation"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="deliverycostallocation",
            name="ship_delivery_cost_alloc_review_state",
        ),
        migrations.AddConstraint(
            model_name="deliverycostallocation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        status="pending",
                        reviewed_by__isnull=True,
                        reviewed_at__isnull=True,
                    )
                    | models.Q(
                        status__in=["approved", "rejected"],
                        reviewed_by__isnull=False,
                        reviewed_at__isnull=False,
                    )
                ),
                name="ship_delivery_cost_alloc_review_state",
            ),
        ),
    ]
