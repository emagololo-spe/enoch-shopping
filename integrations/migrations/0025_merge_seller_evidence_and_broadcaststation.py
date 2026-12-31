from django.db import migrations


class Migration(migrations.Migration):
    """Join two independently-added migrations that share the same parent."""

    dependencies = [
        ("integrations", "0014_seller_evidence_media_type"),
        ("integrations", "0024_broadcaststation"),
    ]

    operations = []
