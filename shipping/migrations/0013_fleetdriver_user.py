# Link an ETG fleet driver to a dedicated authenticated account.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("shipping", "0012_etg_fleet_dispatch"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.AddField(model_name="fleetdriver", name="user", field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="fleet_driver", to=settings.AUTH_USER_MODEL))]
