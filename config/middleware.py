"""Host-based routing for the independent ETG and Enock Shopping apps.

The feature is dormant until ETG_APP_HOST and/or SHOPPING_APP_HOST is set.
The default development and existing hosting routes remain unchanged.
"""
from django.conf import settings


class AppHostRoutingMiddleware:
    """Select an app-specific root URLConf using the validated request host."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(":", 1)[0].strip().lower().rstrip(".")
        etg_host = getattr(settings, "ETG_APP_HOST", "")
        shopping_host = getattr(settings, "SHOPPING_APP_HOST", "")

        if shopping_host and host == shopping_host:
            request.urlconf = "config.shopping_urls"
        elif etg_host and host == etg_host:
            request.urlconf = "config.urls"

        return self.get_response(request)
