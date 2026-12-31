from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0007_refundrequest_return_request"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="refundrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(requested_amount__gt=0),
                name="orders_refund_amount_positive",
            ),
        ),
    ]
