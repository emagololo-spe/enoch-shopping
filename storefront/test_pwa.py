"""Tests for isolated PWA manifests and privacy-safe service workers."""
from django.test import RequestFactory, SimpleTestCase, override_settings

from storefront.context_processors import pwa_context
from storefront.pwa import service_worker


class PwaHostIsolationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @override_settings(SHOPPING_APP_HOST="shop.example.test", ALLOWED_HOSTS=["shop.example.test", "etg.example.test", "localhost"])
    def test_shopping_host_gets_shopping_worker_and_root_scope(self):
        request = self.factory.get("/service-worker.js", HTTP_HOST="shop.example.test")
        response = service_worker(request)
        body = response.content.decode()
        self.assertIn("etg-shopping-shell-v1", body)
        self.assertIn("/shopping-offline.html", body)
        self.assertEqual(response["Service-Worker-Allowed"], "/")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response["Vary"], "Host")

    @override_settings(SHOPPING_APP_HOST="shop.example.test", ALLOWED_HOSTS=["shop.example.test", "etg.example.test", "localhost"])
    def test_etg_host_gets_independent_worker(self):
        request = self.factory.get("/service-worker.js", HTTP_HOST="etg.example.test")
        response = service_worker(request)
        body = response.content.decode()
        self.assertIn("etg-etg-shell-v1", body)
        self.assertIn("/etg-offline.html", body)
        self.assertNotIn("etg-shopping-shell-v1", body)

    @override_settings(SHOPPING_APP_HOST="", ALLOWED_HOSTS=["localhost"])
    def test_shopping_worker_is_not_assumed_without_configured_host(self):
        request = self.factory.get("/service-worker.js", HTTP_HOST="localhost")
        response = service_worker(request)
        self.assertIn("etg-etg-shell-v1", response.content.decode())

    @override_settings(SHOPPING_APP_HOST="shop.example.test")
    def test_shopping_registration_is_enabled_only_on_configured_host(self):
        shopping = self.factory.get("/", HTTP_HOST="shop.example.test:443")
        other = self.factory.get("/", HTTP_HOST="etg.example.test")
        self.assertTrue(pwa_context(shopping)["is_shopping_pwa_host"])
        self.assertFalse(pwa_context(other)["is_shopping_pwa_host"])

    @override_settings(SHOPPING_APP_HOST="")
    def test_shopping_registration_stays_disabled_until_host_is_configured(self):
        request = self.factory.get("/", HTTP_HOST="localhost")
        self.assertFalse(pwa_context(request)["is_shopping_pwa_host"])
