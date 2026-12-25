from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class ETGDashboardRoutingTests(TestCase):
    def test_root_displays_the_etg_group_dashboard(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ENOCK TECHNOLOGIES GROUP")
        self.assertContains(response, "A Global Digital Ecosystem")
        self.assertContains(response, "ETG Products")

    def test_marketplace_homepage_remains_available(self):
        response = self.client.get(reverse("storefront:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enock Shopping Center")

    def test_dashboard_does_not_present_unverified_metrics_as_real_values(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Awaiting verified finance data")
        self.assertContains(response, "No verified balance displayed")



class ETGBusinessOSTests(TestCase):
    def test_business_os_requires_staff_access(self):
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 302)

        User = get_user_model()
        user = User.objects.create_user(
            username="ordinary-customer",
            email="customer@example.test",
            password="test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("storefront:business_os"))
        self.assertEqual(response.status_code, 302)

    def test_staff_can_view_business_os_and_existing_division_registry(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username="etg-staff",
            email="staff@example.test",
            password="test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:business_os"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Business OS")
        self.assertContains(response, "Company and divisions")
        self.assertContains(response, "Access groups")
        self.assertContains(response, "Verified finance registers")
        self.assertContains(response, "No verified income records are available yet")
        self.assertContains(response, "No paid expense records are available yet")
        self.assertContains(response, "Operational review queues")
        self.assertContains(response, "Income awaiting verification")
        self.assertContains(response, "Expenses awaiting review")
        self.assertContains(response, "Asset events awaiting review")
        self.assertContains(response, "Draft budgets")
