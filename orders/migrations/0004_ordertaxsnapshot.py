from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0003_refundrequest"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderTaxSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("jurisdiction_country", models.CharField(max_length=100)),
                ("currency", models.CharField(max_length=10)),
                ("taxable_subtotal", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("taxable_shipping", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("tax_amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("status", models.CharField(choices=[("not_configured", "Not configured"), ("assessed", "Assessed"), ("not_applicable", "Not applicable")], default="not_configured", max_length=20)),
                ("rule_code", models.CharField(blank=True, max_length=48)),
                ("rule_name", models.CharField(blank=True, max_length=160)),
                ("tax_type", models.CharField(blank=True, max_length=16)),
                ("rate", models.DecimalField(blank=True, decimal_places=4, max_digits=7, null=True)),
                ("is_inclusive", models.BooleanField(default=False)),
                ("source_reference", models.CharField(blank=True, max_length=240)),
                ("evidence_reference", models.CharField(blank=True, max_length=240)),
                ("assessment_note", models.TextField(blank=True)),
                ("recorded_at", models.DateTimeField(auto_now_add=True)),
                ("order", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="tax_snapshot", to="orders.order")),
            ],
            options={
                "ordering": ["-recorded_at"],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("taxable_subtotal__gte", 0)), name="orders_tax_subtotal_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("taxable_shipping__gte", 0)), name="orders_tax_shipping_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("tax_amount__gte", 0)), name="orders_tax_amount_nonnegative"),
                ],
            },
        ),
    ]
