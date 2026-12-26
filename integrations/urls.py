from django.urls import path
from . import views

app_name = "integrations"
urlpatterns = [
    path("", views.directory, name="directory"),
    path("business-os/", views.management, name="management"),
    path("business-os/<int:connection_id>/update/", views.update_connection, name="update_connection"),
]
