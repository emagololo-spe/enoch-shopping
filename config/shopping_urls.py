"""Root URLConf for the standalone Enock Shopping host.

Shared APIs, health checks and administrative routes remain available. Only
the storefront root is switched to the marketplace homepage.
"""
from django.urls import include, path
from django.urls.resolvers import URLResolver

from config.urls import urlpatterns as shared_urlpatterns


urlpatterns = [
    pattern
    for pattern in shared_urlpatterns
    if not (
        isinstance(pattern, URLResolver)
        and getattr(pattern, "app_name", None) == "storefront"
    )
]

urlpatterns.append(
    path(
        "",
        include(("storefront.shopping_urls", "storefront"), namespace="storefront"),
    )
)
