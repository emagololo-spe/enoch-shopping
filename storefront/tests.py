from django.test import TestCase
from django.urls import reverse


class ETGDashboardRoutingTests(TestCase):
    def test_root_displays_the_etg_group_dashboard(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ENOCK TECHNOLOGIES GROUP")
        self.assertContains(response, "A Global Digital Ecosystem")
        self.assertContains(response, "ETG Products &amp; Workspaces")

    def test_marketplace_homepage_remains_available(self):
        response = self.client.get(reverse("storefront:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enock Shopping Center")

    def test_dashboard_does_not_present_unverified_metrics_as_real_values(self):
        response = self.client.get(reverse("storefront:etg_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Awaiting verified finance data")
        self.assertContains(response, "No verified balance displayed")
