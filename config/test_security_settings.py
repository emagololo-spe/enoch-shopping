from django.conf import settings
from django.test import SimpleTestCase

from config.settings import (
    _etg_browser_security_defaults,
    _etg_shared_cache_required,
    _etg_validate_database_url,
)


class BrowserSecurityDefaultsTests(SimpleTestCase):
    def test_session_cookie_is_http_only_and_same_site_lax(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, "Lax")

    def test_secure_cookie_flags_follow_debug_mode(self):
        development = _etg_browser_security_defaults(True)
        production = _etg_browser_security_defaults(False)
        self.assertFalse(development["secure_cookies"])
        self.assertTrue(production["secure_cookies"])
        self.assertFalse(development["ssl_redirect"])
        self.assertTrue(production["ssl_redirect"])
        self.assertEqual(production["hsts_seconds"], 31536000)

    def test_browser_response_security_headers_are_configured(self):
        self.assertEqual(settings.SECURE_REFERRER_POLICY, "strict-origin-when-cross-origin")
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")

    def test_production_enables_https_redirect_and_hsts(self):
        production = _etg_browser_security_defaults(False)
        self.assertTrue(production["ssl_redirect"])
        self.assertGreaterEqual(production["hsts_seconds"], 31536000)

    def test_shared_hosting_suffixes_are_not_trusted_wildcards(self):
        self.assertNotIn(".onrender.com", settings.ALLOWED_HOSTS)
        self.assertNotIn(".vercel.app", settings.ALLOWED_HOSTS)
        self.assertFalse(any(
            origin.startswith("https://*.")
            for origin in settings.CSRF_TRUSTED_ORIGINS
        ))


class SharedCacheProductionRequirementTests(SimpleTestCase):
    def test_production_always_requires_shared_cache(self):
        self.assertTrue(_etg_shared_cache_required(False, ""))
        self.assertTrue(_etg_shared_cache_required(False, "false"))

    def test_development_allows_local_cache_unless_opted_in(self):
        self.assertFalse(_etg_shared_cache_required(True, ""))
        self.assertFalse(_etg_shared_cache_required(True, "false"))
        self.assertTrue(_etg_shared_cache_required(True, "true"))

    def test_static_only_image_build_does_not_require_runtime_redis(self):
        self.assertFalse(_etg_shared_cache_required(False, "", static_build=True))


class ProductionDatabaseRequirementTests(SimpleTestCase):
    def test_production_requires_explicit_database_url(self):
        from django.core.exceptions import ImproperlyConfigured
        with self.assertRaisesMessage(ImproperlyConfigured, "managed PostgreSQL"):
            _etg_validate_database_url("", False)

    def test_development_can_use_local_sqlite_fallback(self):
        self.assertEqual(_etg_validate_database_url("", True), "")

    def test_static_only_image_build_can_collect_assets_without_database(self):
        self.assertEqual(
            _etg_validate_database_url("", False, static_build=True), ""
        )


    def test_production_rejects_sqlite_database_url(self):
        from django.core.exceptions import ImproperlyConfigured
        with self.assertRaisesMessage(ImproperlyConfigured, "must point to a PostgreSQL"):
            _etg_validate_database_url("sqlite:///tmp/production.sqlite3", False)

    def test_production_accepts_managed_postgresql_url(self):
        value = "postgresql://etg:example@db.example.test:5432/etg"
        self.assertEqual(_etg_validate_database_url(value, False), value)
