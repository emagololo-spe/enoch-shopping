
from pathlib import Path
import os
from urllib.parse import urlsplit

import dj_database_url


# ============================================================
# BASE
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent


# ============================================================
# ENVIRONMENT / SECURITY
# ============================================================

DEBUG = os.getenv("DEBUG", "False").strip().lower() in {
    "true", "1", "yes"
}

def _etg_browser_security_defaults(debug_mode):
    """Return explicit browser security settings for development or production."""
    production = not bool(debug_mode)
    return {
        "secure_cookies": production,
        "ssl_redirect": production,
        "hsts_seconds": 31536000 if production else 0,
    }


_BROWSER_SECURITY_DEFAULTS = _etg_browser_security_defaults(DEBUG)


def _etg_shared_cache_required(debug_mode, configured_value="", static_build=False):
    """Require cross-worker shared throttling at runtime, not in static-only image builds."""
    if static_build:
        return False
    configured = str(configured_value or "").strip().lower() in {"1", "true", "yes"}
    return not bool(debug_mode) or configured

SECRET_KEY = os.getenv("SECRET_KEY", "")

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-local-development-only-key"
    else:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(
            "Set the SECRET_KEY environment variable before deployment."
        )


# ============================================================
# ALLOWED HOSTS
# ============================================================

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv(
        "ALLOWED_HOSTS",
        "localhost,127.0.0.1",
    ).split(",")
    if host.strip()
]

# Render
render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if render_host:
    ALLOWED_HOSTS.append(render_host)

# Vercel
vercel_url = os.getenv("VERCEL_URL")
if vercel_url:
    ALLOWED_HOSTS.append(vercel_url)

# Platform hostnames are allowlisted only when the exact deployment hostname
# is supplied by the hosting platform or explicitly configured above. Do not
# trust every tenant on a shared hosting suffix such as *.onrender.com.

# Optional independent application hostnames. Leave blank until domains exist.
ETG_APP_HOST = os.getenv("ETG_APP_HOST", "").strip().lower().rstrip(".")
SHOPPING_APP_HOST = os.getenv("SHOPPING_APP_HOST", "").strip().lower().rstrip(".")
for app_host in (ETG_APP_HOST, SHOPPING_APP_HOST):
    if app_host and app_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(app_host)


# ============================================================
# CSRF TRUSTED ORIGINS
# ============================================================

CSRF_TRUSTED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CSRF_TRUSTED_ORIGINS",
        "",
    ).split(",")
    if origin.strip()
]

if render_host:
    CSRF_TRUSTED_ORIGINS.append(
        f"https://{render_host}"
    )

if vercel_url:
    CSRF_TRUSTED_ORIGINS.append(
        f"https://{vercel_url}"
    )

# Remove duplicate origins
for app_host in (ETG_APP_HOST, SHOPPING_APP_HOST):
    if app_host:
        CSRF_TRUSTED_ORIGINS.append(f"https://{app_host}")

CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(CSRF_TRUSTED_ORIGINS)
)


# ============================================================
# APPLICATIONS
# ============================================================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "corsheaders",
    "rest_framework",

    "users",
    "sellers",
    "catalog",
    "cart",
    "orders",
    "reviews",
    "messaging",
    "localization",
    "payments",
    "shipping",
    "notifications",
    "commissions",
    "group_finance",
    "storefront",
    "education",
    "digital_services",
    "advertising",
    "support",
    "integrations",
    "ai_assistant",
]


# ============================================================
# MIDDLEWARE
# ============================================================

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "config.middleware.AppHostRoutingMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# ============================================================
# URL / WSGI
# ============================================================

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"


# ============================================================
# TEMPLATES
# ============================================================

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "storefront" / "templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.debug",
                "django.template.context_processors.media",
                "django.template.context_processors.static",
                "storefront.context_processors.pwa_context",
            ],
        },
    },
]


# ============================================================
# DATABASE
# ============================================================

def _etg_validate_database_url(database_url, debug_mode, static_build=False):
    """Allow SQLite only in development; production requires durable PostgreSQL."""
    value = (database_url or "").strip()
    if not debug_mode and value:
        scheme = urlsplit(value).scheme.lower()
        if scheme not in {"postgres", "postgresql"}:
            from django.core.exceptions import ImproperlyConfigured
            raise ImproperlyConfigured(
                "DATABASE_URL must point to a PostgreSQL database in production."
            )
    if not value and not debug_mode and not static_build:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(
            "Set DATABASE_URL to a managed PostgreSQL database before production startup."
        )
    return value


ETG_STATIC_BUILD = os.getenv("ETG_STATIC_BUILD", "").strip().lower() in {"1", "true", "yes"}
DATABASE_URL = _etg_validate_database_url(
    os.getenv("DATABASE_URL"), DEBUG, static_build=ETG_STATIC_BUILD
)

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=0,
            ssl_require=not DEBUG,
        )
    }
else:
    # Local development fallback only.
    # Configure PostgreSQL through DATABASE_URL in production.
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }



# ============================================================
# CUSTOM USER MODEL
# ============================================================

AUTH_USER_MODEL = "users.User"

# Enforce a baseline password policy for public registration and password resets.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Explicit allowlist of non-secret aliases for ETG central COD deposit accounts.
ETG_COD_APPROVED_DESTINATION_CODES = tuple(
    code.strip() for code in os.getenv("ETG_COD_APPROVED_DESTINATION_CODES", "").split(",") if code.strip()
)


# ============================================================
# DJANGO REST FRAMEWORK
# ============================================================

# Shared cache for cross-worker login, registration, OTP and QR throttling.
# Keep local-memory cache for development; production can require Redis/Valkey.
REDIS_URL = os.getenv("REDIS_URL", "").strip()
ETG_REQUIRE_SHARED_CACHE = _etg_shared_cache_required(
    DEBUG,
    os.getenv("ETG_REQUIRE_SHARED_CACHE", ""),
    static_build=ETG_STATIC_BUILD,
)
if ETG_REQUIRE_SHARED_CACHE and not REDIS_URL:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(
        "ETG_REQUIRE_SHARED_CACHE is enabled but REDIS_URL is not configured."
    )
from config.cache import build_cache_settings
try:
    CACHES = build_cache_settings(REDIS_URL)
except ValueError as exc:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(str(exc)) from exc


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": (
        "rest_framework.pagination.PageNumberPagination"
    ),
    "PAGE_SIZE": 24,
}


# ============================================================
# CORS
# ============================================================

CORS_ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "",
    ).split(",")
    if origin.strip()
]

CORS_ALLOW_CREDENTIALS = True


# ============================================================
# LANGUAGE / TIME
# ============================================================

LANGUAGE_CODE = os.getenv("LANGUAGE_CODE", "en")
TIME_ZONE = os.getenv("TIME_ZONE", "Africa/Kampala")

USE_I18N = True
USE_TZ = True


# ============================================================
# STATIC FILES
# ============================================================

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Customer-facing uploads use local storage by default. Enable S3-compatible
# object storage only after a private bucket and least-privilege identity exist.
ETG_MEDIA_STORAGE_ENABLED = os.getenv(
    "ETG_MEDIA_STORAGE_ENABLED", "false"
).strip().lower() in {"1", "true", "yes"}
ETG_MEDIA_STORAGE_BUCKET = os.getenv(
    "ETG_MEDIA_STORAGE_BUCKET", ""
).strip()
ETG_MEDIA_STORAGE_REGION = os.getenv(
    "ETG_MEDIA_STORAGE_REGION", ""
).strip()
ETG_MEDIA_STORAGE_ENDPOINT_URL = os.getenv(
    "ETG_MEDIA_STORAGE_ENDPOINT_URL", ""
).strip()
ETG_MEDIA_STORAGE_ACCESS_KEY_ID = os.getenv(
    "ETG_MEDIA_STORAGE_ACCESS_KEY_ID", ""
).strip()
ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY = os.getenv(
    "ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY", ""
)

if ETG_MEDIA_STORAGE_ENABLED:
    from django.core.exceptions import ImproperlyConfigured

    if not ETG_MEDIA_STORAGE_BUCKET or not ETG_MEDIA_STORAGE_REGION:
        raise ImproperlyConfigured(
            "ETG media storage requires a bucket name and region."
        )
    if ETG_MEDIA_STORAGE_ENDPOINT_URL and not ETG_MEDIA_STORAGE_ENDPOINT_URL.startswith("https://"):
        raise ImproperlyConfigured(
            "ETG media storage custom endpoints must use HTTPS."
        )
    if bool(ETG_MEDIA_STORAGE_ACCESS_KEY_ID) != bool(ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY):
        raise ImproperlyConfigured(
            "Set both ETG media storage access key and secret, or use the host's workload role."
        )

    DEFAULT_MEDIA_STORAGE = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": ETG_MEDIA_STORAGE_BUCKET,
            "region_name": ETG_MEDIA_STORAGE_REGION,
            "endpoint_url": ETG_MEDIA_STORAGE_ENDPOINT_URL or None,
            "access_key": ETG_MEDIA_STORAGE_ACCESS_KEY_ID or None,
            "secret_key": ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY or None,
            "default_acl": None,
            "file_overwrite": False,
            "querystring_auth": True,
            "querystring_expire": 300,
            "signature_version": "s3v4",
            "object_parameters": {"CacheControl": "max-age=300"},
        },
    }
else:
    DEFAULT_MEDIA_STORAGE = {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    }

STORAGES = {
    "default": DEFAULT_MEDIA_STORAGE,
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedStaticFilesStorage"
        ),
    },
}


# ============================================================
# MEDIA FILES
# ============================================================

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Bound request bodies while keeping large advertising videos streamed to disk
# after Django's small in-memory upload threshold.
DATA_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv("ETG_MAX_REQUEST_BODY_BYTES", str(120 * 1024 * 1024))
)
FILE_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv("ETG_UPLOAD_MEMORY_THRESHOLD_BYTES", str(2 * 1024 * 1024 + 512 * 1024))
)

# Vercel's application filesystem is not persistent storage.
# Configure external object storage for product/ad uploads.


# ============================================================
# CUSTOMER VERIFICATION DELIVERY
# ============================================================

EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend" if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "true").lower() in {"1", "true", "yes"}
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "security@enocktechnologies.com")
ETG_SMS_BACKEND = os.getenv("ETG_SMS_BACKEND", "")
ETG_AI_ALLOWED_HOSTS = [host.strip().lower() for host in os.getenv("ETG_AI_ALLOWED_HOSTS", "").split(",") if host.strip()]
ETG_AI_CONTROL_CENTRE_ENABLED = os.getenv("ETG_AI_CONTROL_CENTRE_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
try:
    ETG_AI_CONTROL_OWNER_USER_ID = int(os.getenv("ETG_AI_CONTROL_OWNER_USER_ID", "0"))
except (TypeError, ValueError):
    ETG_AI_CONTROL_OWNER_USER_ID = 0

# Private trade-document storage remains disabled until a bucket is provisioned
# and its access/encryption controls pass the explicit staff verification.
ETG_TRADE_STORAGE_ENABLED = os.getenv("ETG_TRADE_STORAGE_ENABLED", "false").lower() in {"1", "true", "yes"}
ETG_TRADE_STORAGE_BUCKET = os.getenv("ETG_TRADE_STORAGE_BUCKET", "").strip()
ETG_TRADE_STORAGE_REGION = os.getenv("ETG_TRADE_STORAGE_REGION", "").strip()
ETG_TRADE_STORAGE_ENDPOINT_URL = os.getenv("ETG_TRADE_STORAGE_ENDPOINT_URL", "").strip()
ETG_TRADE_STORAGE_ACCESS_KEY_ID = os.getenv("ETG_TRADE_STORAGE_ACCESS_KEY_ID", "")
ETG_TRADE_STORAGE_SECRET_ACCESS_KEY = os.getenv("ETG_TRADE_STORAGE_SECRET_ACCESS_KEY", "")
ETG_TRADE_STORAGE_KMS_KEY_ID = os.getenv("ETG_TRADE_STORAGE_KMS_KEY_ID", "").strip()

# Evidence uploads are separately disabled until the quarantine writer and scanner are configured.
ETG_TRADE_UPLOAD_ENABLED = os.getenv("ETG_TRADE_UPLOAD_ENABLED", "false").lower() in {"1", "true", "yes"}
ETG_TRADE_UPLOAD_MAX_BYTES = int(os.getenv("ETG_TRADE_UPLOAD_MAX_BYTES", str(20 * 1024 * 1024)))

# Malware scanning is opt-in and requires a separately managed ClamAV daemon.
ETG_TRADE_SCAN_ENABLED = os.getenv("ETG_TRADE_SCAN_ENABLED", "false").lower() in {"1", "true", "yes"}
ETG_TRADE_SCAN_CLAMAV_HOST = os.getenv("ETG_TRADE_SCAN_CLAMAV_HOST", "").strip()
ETG_TRADE_SCAN_CLAMAV_PORT = int(os.getenv("ETG_TRADE_SCAN_CLAMAV_PORT", "3310"))
ETG_TRADE_SCAN_TIMEOUT_SECONDS = int(os.getenv("ETG_TRADE_SCAN_TIMEOUT_SECONDS", "90"))
ETG_TRADE_SCAN_MAX_BYTES = int(os.getenv("ETG_TRADE_SCAN_MAX_BYTES", str(20 * 1024 * 1024)))
ETG_TRADE_SCAN_POLL_SECONDS = int(os.getenv("ETG_TRADE_SCAN_POLL_SECONDS", "5"))


# General media malware scanning is independent from trade-evidence scanning.
# Seller product-image uploads remain disabled until durable storage and a live scanner are verified.
ETG_PRODUCT_IMAGE_UPLOAD_ENABLED = os.getenv("ETG_PRODUCT_IMAGE_UPLOAD_ENABLED", "false").lower() in {"1", "true", "yes"}
ETG_MEDIA_IMAGE_MAX_BYTES = int(os.getenv("ETG_MEDIA_IMAGE_MAX_BYTES", str(5 * 1024 * 1024)))
ETG_SELLER_EVIDENCE_MAX_BYTES = int(os.getenv("ETG_SELLER_EVIDENCE_MAX_BYTES", str(10 * 1024 * 1024)))
ETG_SELLER_EVIDENCE_MAX_BYTES = int(os.getenv("ETG_SELLER_EVIDENCE_MAX_BYTES", str(10 * 1024 * 1024)))
ETG_MEDIA_VIDEO_MAX_BYTES = int(os.getenv("ETG_MEDIA_VIDEO_MAX_BYTES", str(100 * 1024 * 1024)))
ETG_MEDIA_SCAN_ENABLED = os.getenv("ETG_MEDIA_SCAN_ENABLED", "false").lower() in {"1", "true", "yes"}
ETG_MEDIA_SCAN_CLAMAV_HOST = os.getenv("ETG_MEDIA_SCAN_CLAMAV_HOST", "").strip()
ETG_MEDIA_SCAN_CLAMAV_PORT = int(os.getenv("ETG_MEDIA_SCAN_CLAMAV_PORT", "3310"))
ETG_MEDIA_SCAN_TIMEOUT_SECONDS = int(os.getenv("ETG_MEDIA_SCAN_TIMEOUT_SECONDS", "120"))
ETG_MEDIA_SCAN_MAX_BYTES = int(os.getenv("ETG_MEDIA_SCAN_MAX_BYTES", str(100 * 1024 * 1024)))
ETG_MEDIA_SCAN_POLL_SECONDS = int(os.getenv("ETG_MEDIA_SCAN_POLL_SECONDS", "5"))
ETG_MEDIA_SCAN_MAX_ATTEMPTS = int(os.getenv("ETG_MEDIA_SCAN_MAX_ATTEMPTS", "3"))
ETG_WORKER_HEARTBEAT_STALE_SECONDS = int(os.getenv("ETG_WORKER_HEARTBEAT_STALE_SECONDS", "180"))

# ============================================================
# DEFAULT PRIMARY KEY
# ============================================================

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ============================================================
# SESSION / CSRF COOKIES
# ============================================================

SESSION_COOKIE_SECURE = _BROWSER_SECURITY_DEFAULTS["secure_cookies"]
CSRF_COOKIE_SECURE = _BROWSER_SECURITY_DEFAULTS["secure_cookies"]

SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False

SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"


# ============================================================
# HTTPS / REVERSE PROXY
# ============================================================

SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO",
    "https",
)

# Browser-facing cookie and response protections. Secure flags follow the
# deployment's HTTPS mode so local HTTP development remains usable.
SESSION_COOKIE_SECURE = _BROWSER_SECURITY_DEFAULTS["secure_cookies"]
CSRF_COOKIE_SECURE = _BROWSER_SECURITY_DEFAULTS["secure_cookies"]
SECURE_SSL_REDIRECT = _BROWSER_SECURITY_DEFAULTS["ssl_redirect"]
SECURE_HSTS_SECONDS = _BROWSER_SECURITY_DEFAULTS["hsts_seconds"]
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"


# ============================================================
# PRODUCTION SECURITY
# ============================================================

if not DEBUG:
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False

    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"


# ============================================================
# LOGIN / LOGOUT
# ============================================================

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"


# ============================================================
# LOGGING
# ============================================================

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "WARNING",
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": True,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}


# ETG trade evidence retention is a configurable business policy, not a legal rule.
ETG_TRADE_EVIDENCE_RETENTION_DAYS = int(os.getenv("ETG_TRADE_EVIDENCE_RETENTION_DAYS", "3650"))
