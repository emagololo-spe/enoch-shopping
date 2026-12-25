from django.urls import include, path

from .urls import urlpatterns as project_urlpatterns

urlpatterns = [
    *project_urlpatterns,
    path("api/advertising/", include("advertising.urls")),
]
