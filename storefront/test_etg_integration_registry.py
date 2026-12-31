from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from integrations.product_registry import product_integration_registry


User = get_user_model()


class ETGIntegrationRegistryViewTests(TestCase):
    def test_registry_requires_login(self):
        response = self.client.get(reverse("storefront:etg_integration_registry"))
        self.assertEqual(response.status_code, 302)

    def test_non_owner_staff_cannot_view_registry(self):
        staff = User.objects.create_user(
            username="registry-staff",
            email="registry-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("storefront:etg_integration_registry"))
        self.assertEqual(response.status_code, 403)

    def test_group_owner_sees_products_and_only_registered_capabilities(self):
        owner = User.objects.create_user(
            username="registry-owner",
            email="registry-owner@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(owner)
        response = self.client.get(reverse("storefront:etg_integration_registry"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Product Integration Registry")
        self.assertContains(response, "Enock Shopping")
        self.assertContains(response, "marketplace.catalogue.search")
        self.assertContains(response, "No callable capability is registered")
        self.assertEqual(len(response.context["products"]), 15)
        self.assertEqual(response.context["registered_capability_count"], 1)
        self.assertEqual(response.context["integrated_product_count"], 1)

    def test_registry_is_read_only_and_does_not_mutate_capability_allowlist(self):
        before = product_integration_registry()
        owner = User.objects.create_user(
            username="registry-owner-readonly",
            email="registry-owner-readonly@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(owner)
        response = self.client.post(
            reverse("storefront:etg_integration_registry"),
            data={"action": "enable", "product": "finance-payments"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(product_integration_registry(), before)
