import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0004_ordertaxsnapshot"),
    ]

    operations = [
        migrations.CreateModel(
            name="StockReservation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity", models.PositiveIntegerField()),
                ("state", models.CharField(choices=[("active", "Active"), ("consumed", "Consumed"), ("released", "Released")], default="active", max_length=12)),
                ("expires_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("release_reason", models.CharField(blank=True, max_length=80)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("order_item", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="stock_reservation", to="orders.orderitem")),
            ],
            options={
                "ordering": ["created_at", "pk"],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="orders_reservation_qty_positive"),
                ],
            },
        ),
        migrations.CreateModel(
            name="StockReservationEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("consumed", "Consumed"), ("released", "Released")], max_length=12)),
                ("reason", models.CharField(max_length=160)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("reservation", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="orders.stockreservation")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
