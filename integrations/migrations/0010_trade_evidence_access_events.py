from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0009_trade_evidence_scanning_state"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TradeEvidenceAccessEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("storage_key", models.CharField(max_length=500)),
                ("delivery_method", models.CharField(default="authenticated_stream", max_length=32)),
                ("accessed_at", models.DateTimeField(auto_now_add=True)),
                ("accessed_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="trade_evidence_access_events", to=settings.AUTH_USER_MODEL)),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="access_events", to="integrations.tradeevidencerecord")),
            ],
            options={"ordering": ("-accessed_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="tradeevidenceaccessevent",
            index=models.Index(fields=["evidence", "accessed_at"], name="trade_evidence_access_idx"),
        ),
    ]
