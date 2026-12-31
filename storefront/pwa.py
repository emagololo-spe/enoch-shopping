"""Host-specific, privacy-preserving PWA service worker response."""
from django.conf import settings
from django.http import HttpResponse


def service_worker(request):
    host = request.get_host().split(":", 1)[0].strip().lower().rstrip(".")
    shopping_host = getattr(settings, "SHOPPING_APP_HOST", "")
    is_shopping = bool(shopping_host and host == shopping_host)
    app = "shopping" if is_shopping else "etg"
    offline_path = f"/static/storefront/pwa/{app}-offline.html"
    cache_name = f"etg-{app}-shell-v1"

    script = f"""
const CACHE_NAME = "{cache_name}";
const OFFLINE_URL = "{offline_path}";
const STATIC_PREFIX = "/static/";
self.addEventListener("install", (event) => {{
  event.waitUntil((async () => {{
    const cache = await caches.open(CACHE_NAME);
    await cache.add(new Request(OFFLINE_URL, {{cache: "reload"}}));
    await self.skipWaiting();
  }})());
}});
self.addEventListener("activate", (event) => {{
  event.waitUntil((async () => {{
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => key.startsWith("etg-{app}-shell-") && key !== CACHE_NAME).map((key) => caches.delete(key)));
    await self.clients.claim();
  }})());
}});
self.addEventListener("fetch", (event) => {{
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Never cache navigations, API responses, account data, messages, orders,
  // checkout, payments, admin or staff pages. Serve a neutral offline page only.
  if (request.mode === "navigate") {{
    event.respondWith(fetch(request).catch(async () => {{
      const cache = await caches.open(CACHE_NAME);
      return (await cache.match(OFFLINE_URL)) || Response.error();
    }}));
    return;
  }}

  // Cache only same-origin static assets. No API or user-specific data enters
  // this cache. Cache writes are best-effort and never block the response.
  if (url.pathname.startsWith(STATIC_PREFIX)) {{
    event.respondWith((async () => {{
      const cache = await caches.open(CACHE_NAME);
      const cached = await cache.match(request);
      if (cached) return cached;
      const response = await fetch(request);
      if (response.ok && response.type === "basic") {{
        await cache.put(request, response.clone());
      }}
      return response;
    }})());
  }}
}});
"""
    response = HttpResponse(script, content_type="application/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-store"
    response["Vary"] = "Host"
    response["X-Content-Type-Options"] = "nosniff"
    return response
