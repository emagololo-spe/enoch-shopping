"""Cache configuration helpers for ETG's shared abuse-control state.

Redis/Valkey is optional for local development. Production can require it via
ETG_REQUIRE_SHARED_CACHE=true so rate limits are not silently process-local.
"""
from urllib.parse import urlsplit


def build_cache_settings(redis_url=""):
    redis_url = (redis_url or "").strip()
    if not redis_url:
        return {
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "etg-local-development-cache",
                "TIMEOUT": 300,
            }
        }

    parsed = urlsplit(redis_url)
    if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
        raise ValueError("REDIS_URL must be a valid redis:// or rediss:// URL.")

    return {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": redis_url,
            "KEY_PREFIX": "etg",
            "TIMEOUT": 300,
            "OPTIONS": {
                "socket_connect_timeout": 3,
                "socket_timeout": 3,
                "health_check_interval": 30,
            },
        }
    }
