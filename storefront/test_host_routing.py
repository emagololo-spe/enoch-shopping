"""Regression tests for independent ETG and Enock Shopping host applications."""
from django.conf import settings
from types import SimpleNamespace

from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import Resolver404, resolve

from config.middleware import AppHostRoutingMiddleware
from storefront.views import etg_account_profile, etg_dashboard


class AppHostRoutingMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @override_settings(
        ALLOWED_HOSTS=["etg.example.test", "shop.example.test", "localhost"],
        ETG_APP_HOST="etg.example.test",
        SHOPPING_APP_HOST="shop.example.test",
    )
    def test_etg_host_selects_group_urlconf(self):
        request = self.factory.get("/", HTTP_HOST="etg.example.test")
        response = AppHostRoutingMiddleware(self._response_with_urlconf)(request)
        self.assertEqual(response.content.decode(), "config.urls")

    @override_settings(
        ALLOWED_HOSTS=["etg.example.test", "shop.example.test", "localhost"],
        ETG_APP_HOST="etg.example.test",
        SHOPPING_APP_HOST="shop.example.test",
    )
    def test_shopping_host_selects_marketplace_urlconf(self):
        request = self.factory.get("/", HTTP_HOST="shop.example.test:443")
        response = AppHostRoutingMiddleware(self._response_with_urlconf)(request)
        self.assertEqual(response.content.decode(), "config.shopping_urls")

    @override_settings(
        ALLOWED_HOSTS=["etg.example.test", "shop.example.test", "localhost"],
        ETG_APP_HOST="etg.example.test",
        SHOPPING_APP_HOST="shop.example.test",
    )
    def test_unconfigured_host_keeps_default_urlconf(self):
        request = self.factory.get("/", HTTP_HOST="localhost")
        response = AppHostRoutingMiddleware(self._response_with_urlconf)(request)
        self.assertEqual(response.content.decode(), "default")

    @staticmethod
    def _response_with_urlconf(request):
        from django.http import HttpResponse

        return HttpResponse(getattr(request, "urlconf", "default"))


class IndependentApplicationUrlTests(SimpleTestCase):
    def test_shopping_root_is_marketplace_home_not_etg_dashboard(self):
        match = resolve("/", urlconf="config.shopping_urls")
        self.assertEqual(match.url_name, "shopping_home")
        self.assertEqual(match.func.__name__, "home")

    def test_etg_root_remains_group_dashboard(self):
        match = resolve("/", urlconf="config.urls")
        self.assertEqual(match.url_name, "etg_dashboard")

    def test_etg_staff_login_is_not_exposed_on_shopping_host(self):
        with self.assertRaises(Resolver404):
            resolve("/etg/login/", urlconf="config.shopping_urls")

    def test_session_cookie_is_host_only(self):
        self.assertIsNone(getattr(settings, "SESSION_COOKIE_DOMAIN", None))


class EtgWorkspaceAccessTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.non_staff_user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_staff=False,
        )

    def test_non_staff_user_cannot_open_etg_dashboard(self):
        request = self.factory.get("/")
        request.user = self.non_staff_user
        response = etg_dashboard(request)
        self.assertEqual(response.status_code, 302)

    def test_non_staff_user_cannot_open_etg_account_profile(self):
        request = self.factory.get("/etg/account/")
        request.user = self.non_staff_user
        response = etg_account_profile(request)
        self.assertEqual(response.status_code, 302)
