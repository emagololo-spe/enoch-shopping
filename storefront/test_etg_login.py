"""Regression tests for the dedicated ETG staff sign-in workspace."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


User = get_user_model()


class ETGStaffLoginTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="etg-operator",
            email="operator@etg.example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="market-customer",
            email="customer@shop.example.test",
            password="Strong-test-password-123",
        )

    def test_etg_login_page_is_a_distinct_staff_portal(self):
        response = self.client.get(reverse("storefront:etg_login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "STAFF ACCESS")
        self.assertContains(response, "ELEVATE TECHNOLOGIES GROUP")
        self.assertContains(response, "Enock Shopping customer and seller accounts cannot access this portal")

    def test_staff_can_sign_in_using_email(self):
        response = self.client.post(reverse("storefront:etg_login"), {
            "username": self.staff.email,
            "password": "Strong-test-password-123",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/")
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(self.staff.pk))

    def test_marketplace_customer_cannot_sign_in_to_etg_workspace(self):
        response = self.client.post(reverse("storefront:etg_login"), {
            "username": self.customer.email,
            "password": "Strong-test-password-123",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not authorised for the ETG Group Workspace")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_etg_dashboard_redirects_unauthenticated_visitors_to_etg_login(self):
        response = self.client.get("/")
        self.assertRedirects(response, "/etg/login/?next=/")

    def test_etg_profile_redirects_unauthenticated_visitors_to_etg_login(self):
        response = self.client.get("/etg/account/")
        self.assertRedirects(response, "/etg/login/?next=/etg/account/")
