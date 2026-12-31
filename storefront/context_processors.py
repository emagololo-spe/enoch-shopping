"""Template context for host-specific PWA registration."""


def pwa_context(request):
    configured_host = getattr(request, "META", {}).get("HTTP_HOST", "")
    configured_host = configured_host.split(":", 1)[0].strip().lower().rstrip(".")
    from django.conf import settings

    shopping_host = getattr(settings, "SHOPPING_APP_HOST", "")
    return {
        "is_shopping_pwa_host": bool(shopping_host and configured_host == shopping_host),
    }
