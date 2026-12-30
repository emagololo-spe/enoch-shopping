from django.contrib.auth import get_user_model
from django.test import TestCase
from django.contrib.auth.models import Group


class ETGHealthCentreTests(TestCase):
    def test_health_centre_requires_staff_login(self):
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/etg/login/", response.url)

    def test_marketplace_customer_cannot_open_health_centre(self):
        user = get_user_model().objects.create_user(
            username="health-customer", email="health-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 403)

    def test_staff_can_view_read_only_health_overview(self):
        user = get_user_model().objects.create_user(
            username="health-staff", email="health-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        group = Group.objects.create(name="ETG:DIVISION:infrastructure:supervisor")
        user.groups.add(group)
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Application Health &amp; Quality Centre")
        self.assertContains(response, "Database connection")
        self.assertContains(response, "Background workers")
        self.assertContains(response, "External integrations")
        self.assertContains(response, "read-only")
        self.assertIn("no-cache", response["Cache-Control"])

    def test_ordinary_staff_without_operations_scope_is_forbidden(self):
        user = get_user_model().objects.create_user(
            username="ordinary-staff", email="ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_view_health_centre(self):
        user = get_user_model().objects.create_superuser(
            username="health-owner", email="health-owner@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)


    def test_health_centre_reports_payment_readiness_without_exposing_credentials(self):
        from unittest.mock import patch

        user = get_user_model().objects.create_superuser(
            username="health-payment-owner", email="health-payment-owner@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        with patch.dict("os.environ", {
            "MTN_MOMO_SUBSCRIPTION_KEY": "private-subscription-value",
            "MTN_MOMO_API_USER": "private-api-user",
            "MTN_MOMO_API_KEY": "private-api-key",
            "MTN_MOMO_BASE_URL": "https://sandbox.momodeveloper.mtn.com",
            "MTN_MOMO_TARGET_ENVIRONMENT": "sandbox",
            "STRIPE_SECRET_KEY": "sk_test_private-value",
        }, clear=False):
            response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "MTN MoMo collection and status")
        self.assertContains(response, "Airtel Money Uganda")
        self.assertContains(response, "Card processing")
        self.assertContains(response, "Payment webhooks")
        self.assertNotContains(response, "private-subscription-value")
        self.assertNotContains(response, "private-api-key")
        self.assertNotContains(response, "sk_test_private-value")
        self.assertContains(response, "fail closed")

    def test_public_liveness_endpoint_discloses_no_diagnostic_details(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "etg-platform"})
