from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from integrations.request_models import IntegrationRequest
from users.models import ETGProductOwnerAppointment


User = get_user_model()


class ETGIntegrationRequestViewTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="integration-owner", email="owner@example.test",
            password="Strong-test-password-123", is_staff=True, is_superuser=True,
        )
        self.product_owner = User.objects.create_user(
            username="appointed-owner", email="appointed@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.other_staff = User.objects.create_user(
            username="other-integration-staff", email="other@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        ETGProductOwnerAppointment.objects.create(
            product_slug="enock-shopping", owner=self.product_owner,
            appointed_by=self.owner,
        )

    def payload(self):
        return {
            "action": "submit",
            "product_slug": "enock-shopping",
            "capability_name": "marketplace.catalogue.view",
            "purpose": "Read public catalogue information for an approved ETG service.",
            "provider_name": "ETG internal service",
            "documentation_url": "https://example.org/docs",
            "data_classification": "public",
            "requested_scopes": "catalogue:read",
            "data_fields": "Public product title and displayed price.",
            "auth_summary": "Authenticated session and server-side permissions.",
            "audit_summary": "Record actor, request id and result only.",
            "failure_summary": "Fail closed on timeout; no automatic writes.",
            "test_evidence_summary": "Contract tests and security review required.",
        }

    def test_login_required(self):
        response = self.client.get(reverse("storefront:etg_integration_requests"))
        self.assertEqual(response.status_code, 302)

    def test_appointed_product_owner_can_open_workspace_and_submit(self):
        self.client.force_login(self.product_owner)
        page = self.client.get(reverse("storefront:etg_integration_requests"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Integration Requests")
        self.assertContains(page, "Enock Shopping")
        response = self.client.post(reverse("storefront:etg_integration_requests"), self.payload())
        self.assertEqual(response.status_code, 302)
        self.assertTrue(IntegrationRequest.objects.filter(created_by=self.product_owner).exists())

    def test_unappointed_staff_cannot_open_workspace(self):
        self.client.force_login(self.other_staff)
        response = self.client.get(reverse("storefront:etg_integration_requests"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["products"], [])

    def test_customer_is_denied(self):
        customer = User.objects.create_user(
            username="market-customer", email="customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get(reverse("storefront:etg_integration_requests"))
        self.assertEqual(response.status_code, 403)

    def test_group_owner_can_see_all_requests_and_product_options(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:etg_integration_requests"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_group_owner"])
        self.assertEqual(len(response.context["products"]), 15)
        self.assertContains(response, "All integration requests")
