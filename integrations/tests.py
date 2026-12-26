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


class PartnerNetworkTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.staff = get_user_model().objects.create_user(
            username="partner-staff", email="partner-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )

    def test_public_directory_only_shows_verified_and_published_organisations(self):
        from .models import PartnerOrganisation
        PartnerOrganisation.objects.create(name="Unverified Prospect", status="prospect", is_public=True)
        PartnerOrganisation.objects.create(name="Verified but Private", status="verified", is_public=False)
        PartnerOrganisation.objects.create(
            name="ETG Verified Partner", country="Uganda", sector="Technology",
            status="verified", is_public=True,
            public_summary="Approved public partner profile.",
        )
        response = self.client.get(reverse("integrations:partner_network"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Verified Partner")
        self.assertNotContains(response, "Unverified Prospect")
        self.assertNotContains(response, "Verified but Private")

    def test_public_enquiry_submission_creates_new_unapproved_record(self):
        from .models import PartnershipEnquiry
        response = self.client.post(reverse("integrations:partner_network"), {
            "contact_name": "A Partner", "email": "partner@example.test",
            "organisation_name": "Example Organisation", "country": "Uganda",
            "partnership_type": "technology", "message": "We would like to discuss an API partnership.",
        })
        self.assertEqual(response.status_code, 302)
        enquiry = PartnershipEnquiry.objects.get()
        self.assertEqual(enquiry.status, PartnershipEnquiry.Status.NEW)
        self.assertEqual(enquiry.organisation_name, "Example Organisation")

    def test_invalid_enquiry_is_not_saved(self):
        from .models import PartnershipEnquiry
        response = self.client.post(reverse("integrations:partner_network"), {
            "contact_name": "A Partner", "email": "not-an-email",
            "organisation_name": "Example Organisation", "country": "Uganda",
            "partnership_type": "unknown", "message": "Proposal",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(PartnershipEnquiry.objects.count(), 0)

    def test_honeypot_submission_is_not_saved(self):
        from .models import PartnershipEnquiry
        response = self.client.post(reverse("integrations:partner_network"), {
            "company_website": "spam.example", "contact_name": "Bot",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PartnershipEnquiry.objects.count(), 0)

    def test_staff_can_review_enquiries_but_customers_cannot(self):
        from django.contrib.auth import get_user_model
        from .models import PartnershipEnquiry
        enquiry = PartnershipEnquiry.objects.create(
            contact_name="A Partner", email="partner@example.test",
            organisation_name="Example Organisation", country="Uganda",
            partnership_type="technology", message="Proposal",
        )
        self.assertEqual(self.client.get(reverse("integrations:partnership_enquiries")).status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("integrations:partnership_enquiries")).status_code, 200)
        response = self.client.post(reverse("integrations:update_partnership_enquiry", args=[enquiry.pk]), {"status": "reviewing"})
        self.assertEqual(response.status_code, 302)
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, PartnershipEnquiry.Status.REVIEWING)
        self.assertEqual(enquiry.reviewed_by, self.staff)

    def test_verified_organisation_cannot_be_published_if_status_is_changed(self):
        from .models import PartnerOrganisation
        partner = PartnerOrganisation.objects.create(name="Test Partner", status="verified", is_public=True)
        partner.status = PartnerOrganisation.Status.SUSPENDED
        partner.save()
        partner.refresh_from_db()
        self.assertFalse(partner.is_public)
        self.assertIsNone(partner.verified_at)
