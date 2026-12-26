from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .models import IntegrationConnection, IntegrationProvider
from .services import record_successful_connection_check


class GlobalConnectTests(TestCase):
    def setUp(self):
        self.provider = IntegrationProvider.objects.create(name="Test Provider", slug="test-provider", category=IntegrationProvider.Category.DEVELOPER)
        self.connection = IntegrationConnection.objects.create(provider=self.provider, status=IntegrationConnection.Status.AVAILABLE)
        User = get_user_model()
        self.customer = User.objects.create_user(username="connect-customer", email="connect-customer@example.test", password="Strong-test-password-123")
        self.staff = User.objects.create_user(username="connect-staff", email="connect-staff@example.test", password="Strong-test-password-123", is_staff=True)

    def test_directory_requires_login_and_lists_provider_state(self):
        self.assertEqual(self.client.get(reverse("integrations:directory")).status_code, 302)
        self.client.force_login(self.customer)
        response = self.client.get(reverse("integrations:directory"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Provider")
        self.assertContains(response, "No verified live connection recorded.")

    def test_staff_management_is_private(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("integrations:management")).status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("integrations:management")).status_code, 200)

    def test_staff_cannot_manually_mark_provider_connected(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("integrations:update_connection", args=[self.connection.pk]), {
            "status": "connected", "credential_reference": "TEST_SECRET", "configuration_note": "test"
        })
        self.assertEqual(response.status_code, 302)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.AVAILABLE)
        self.assertEqual(self.connection.credential_reference, "")

    def test_staff_can_record_non_secret_configuration_reference(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("integrations:update_connection", args=[self.connection.pk]), {
            "status": "credentials_pending", "credential_reference": "ETG_GOOGLE_CLIENT_ID", "configuration_note": "Awaiting OAuth adapter"
        })
        self.assertEqual(response.status_code, 302)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.CREDENTIALS_PENDING)
        self.assertEqual(self.connection.credential_reference, "ETG_GOOGLE_CLIENT_ID")

    def test_seed_catalogue_includes_uganda_payment_and_cloud_options(self):
        self.assertTrue(IntegrationProvider.objects.filter(slug="mtn-momo").exists())
        self.assertTrue(IntegrationProvider.objects.filter(slug="airtel-money").exists())
        self.assertTrue(IntegrationProvider.objects.filter(slug="render").exists())
        self.assertTrue(IntegrationProvider.objects.filter(slug="dhl-express").exists())

    def test_connected_state_requires_verification_timestamp(self):
        from django.utils import timezone
        self.connection.status = IntegrationConnection.Status.CONNECTED
        self.connection.last_verified_at = timezone.now()
        with self.assertRaises(ValueError):
            self.connection.save()

    def test_only_successful_verifier_marks_connected(self):
        record_successful_connection_check(self.connection.pk, verifier=lambda _connection: True)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.CONNECTED)
        self.assertIsNotNone(self.connection.last_verified_at)

    def test_failed_verifier_does_not_mark_connected(self):
        record_successful_connection_check(self.connection.pk, verifier=lambda _connection: False)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.ERROR)
        self.assertIsNone(self.connection.last_verified_at)
