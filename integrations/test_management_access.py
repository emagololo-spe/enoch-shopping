from django.test import TestCase
from django.urls import reverse

from users.models import User
from .models import IntegrationProvider, IntegrationConnection


class IntegrationManagementAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner", email="owner@example.test",
            password="Strong-pass-123!", is_staff=True, is_superuser=True,
        )
        self.staff = User.objects.create_user(
            username="staff", email="staff@example.test",
            password="Strong-pass-123!", is_staff=True,
        )
        self.provider = IntegrationProvider.objects.create(
            name="Access Test Provider", slug="access-test-provider",
            category=IntegrationProvider.Category.OTHER,
        )
        self.connection = IntegrationConnection.objects.create(
            provider=self.provider,
            status=IntegrationConnection.Status.AVAILABLE,
        )

    def test_only_group_owner_can_view_connection_management(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("integrations:management"))
        self.assertEqual(response.status_code, 403)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("integrations:management"))
        self.assertEqual(response.status_code, 200)

    def test_only_group_owner_can_update_provider_connection(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("integrations:update_connection", args=[self.connection.pk]),
            {"status": IntegrationConnection.Status.DISCONNECTED},
        )
        self.assertEqual(response.status_code, 403)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.AVAILABLE)
