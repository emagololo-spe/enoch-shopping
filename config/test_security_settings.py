from django.conf import settings
from django.test import SimpleTestCase


class BrowserSecurityDefaultsTests(SimpleTestCase):
    def test_session_cookie_is_http_only_and_same_site_lax(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, "Lax")

    def test_secure_cookie_flags_follow_debug_mode(self):
        self.assertEqual(settings.SESSION_COOKIE_SECURE, not settings.DEBUG)
        self.assertEqual(settings.CSRF_COOKIE_SECURE, not settings.DEBUG)

    def test_browser_response_security_headers_are_configured(self):
        self.assertEqual(settings.SECURE_REFERRER_POLICY, "strict-origin-when-cross-origin")
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")

    def test_production_enables_https_redirect_and_hsts(self):
        if settings.DEBUG:
            self.skipTest("Production-only HTTPS controls are disabled for local DEBUG mode.")
        self.assertTrue(settings.SECURE_SSL_REDIRECT)
        self.assertGreaterEqual(settings.SECURE_HSTS_SECONDS, 31536000)

    def test_shared_hosting_suffixes_are_not_trusted_wildcards(self):
        self.assertNotIn(".onrender.com", settings.ALLOWED_HOSTS)
        self.assertNotIn(".vercel.app", settings.ALLOWED_HOSTS)
        self.assertFalse(any(
            origin.startswith("https://*.")
            for origin in settings.CSRF_TRUSTED_ORIGINS
        ))
