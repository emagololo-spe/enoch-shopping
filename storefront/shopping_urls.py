"""URL patterns for the standalone Enock Shopping application."""
from django.urls import path

from . import urls as shared_urls
from . import views


app_name = "storefront"

# Keep existing marketplace routes and named URLs, but do not expose the ETG
# dashboard as the Shopping app's root page.
urlpatterns = [
    path("", views.home, name="shopping_home"),
] + [
    pattern
    for pattern in shared_urls.urlpatterns
    if getattr(pattern, "name", None) not in {"etg_dashboard", "etg_login"}
]
