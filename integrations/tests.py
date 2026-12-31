from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import Mock, patch
from io import BytesIO
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import (
    IntegrationConnection, IntegrationProvider, PartnerOrganisation,
    PartnershipEnquiry, TradeEnquiry, TradeOpportunity, TradePartyProfile, TradeComplianceReview, TradeEvidenceRecord, TradeEvidenceScanEvent,
)
from .services import record_successful_connection_check
from .private_storage import verify_private_trade_storage
from .trade_scanning import record_trusted_scan_result
from .clamav_scanner import ClamAVScanner, MalwareScanError
from .management.commands.process_trade_evidence_scans import Command as TradeScanWorkerCommand
from django.core.management.base import CommandError


def grant_global_trade_supervisor(user):
    from django.contrib.auth.models import Group
    group, _created = Group.objects.get_or_create(
        name="ETG:DIVISION:global-trade:supervisor"
    )
    user.groups.add(group)
    return user


class GlobalConnectTests(TestCase):
    def setUp(self):
        self.provider = IntegrationProvider.objects.create(name="Test Provider", slug="test-provider", category=IntegrationProvider.Category.DEVELOPER)
        self.connection = IntegrationConnection.objects.create(provider=self.provider, status=IntegrationConnection.Status.AVAILABLE)
        User = get_user_model()
        self.customer = User.objects.create_user(username="connect-customer", email="connect-customer@example.test", password="Strong-test-password-123")
        self.staff = User.objects.create_user(username="connect-staff", email="connect-staff@example.test", password="Strong-test-password-123", is_staff=True)
        self.owner = User.objects.create_user(username="connect-owner", email="connect-owner@example.test", password="Strong-test-password-123", is_staff=True, is_superuser=True)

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
        self.assertEqual(self.client.get(reverse("integrations:management")).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("integrations:management")).status_code, 200)

    def test_staff_cannot_manually_mark_provider_connected(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("integrations:update_connection", args=[self.connection.pk]), {
            "status": "connected", "credential_reference": "TEST_SECRET", "configuration_note": "test"
        })
        self.assertEqual(response.status_code, 403)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.AVAILABLE)
        self.assertEqual(self.connection.credential_reference, "")

    def test_group_owner_cannot_manually_mark_provider_connected(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("integrations:update_connection", args=[self.connection.pk]), {
            "status": "connected", "credential_reference": "ETG_PROVIDER_KEY", "configuration_note": "Manual activation attempt"
        })
        self.assertEqual(response.status_code, 302)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, IntegrationConnection.Status.AVAILABLE)
        self.assertEqual(self.connection.credential_reference, "")

    def test_staff_can_record_non_secret_configuration_reference(self):
        self.client.force_login(self.owner)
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


    def test_directory_shows_health_only_after_a_verified_connection(self):
        from django.utils import timezone
        self.connection.health_status = "healthy"
        self.connection.last_health_check_at = timezone.now()
        self.connection.save(update_fields=("health_status", "last_health_check_at", "updated_at"))
        record_successful_connection_check(self.connection.pk, verifier=lambda _connection: True)
        self.connection.refresh_from_db()

        self.client.force_login(self.customer)
        response = self.client.get(reverse("integrations:directory"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Connection:")
        self.assertContains(response, "Healthy")
        self.assertContains(response, "Last health check:")


    def test_broadcast_directory_only_shows_verified_published_stations(self):
        from .models import BroadcastStation
        BroadcastStation.objects.create(
            name="Unverified TV", country="Uganda",
            media_type=BroadcastStation.MediaType.TELEVISION,
            is_verified=False, is_listed=True,
        )
        BroadcastStation.objects.create(
            name="Verified but private radio", country="Uganda",
            media_type=BroadcastStation.MediaType.RADIO,
            is_verified=True, is_listed=False,
        )
        BroadcastStation.objects.create(
            name="ETG Listed Radio", country="Uganda", language="English",
            media_type=BroadcastStation.MediaType.RADIO,
            website_url="https://radio.example.test/",
            is_verified=True, is_listed=True,
        )
        response = self.client.get(reverse("integrations:broadcast_directory"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ETG Listed Radio")
        self.assertNotContains(response, "Unverified TV")
        self.assertNotContains(response, "Verified but private radio")


    def test_broadcast_directory_filters_by_media_type_and_country(self):
        from .models import BroadcastStation
        BroadcastStation.objects.create(
            name="Uganda Radio", country="Uganda",
            media_type=BroadcastStation.MediaType.RADIO,
            is_verified=True, is_listed=True,
        )
        BroadcastStation.objects.create(
            name="Kenya TV", country="Kenya",
            media_type=BroadcastStation.MediaType.TELEVISION,
            is_verified=True, is_listed=True,
        )
        response = self.client.get(
            reverse("integrations:broadcast_directory"),
            {"type": "radio", "country": "Uganda"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Uganda Radio")
        self.assertNotContains(response, "Kenya TV")

    def test_unverifying_station_automatically_removes_public_listing(self):
        from .models import BroadcastStation
        station = BroadcastStation.objects.create(
            name="Review Station", country="Uganda",
            media_type=BroadcastStation.MediaType.RADIO,
            is_verified=True, is_listed=True,
        )
        self.assertIsNotNone(station.verified_at)
        station.is_verified = False
        station.save()
        station.refresh_from_db()
        self.assertFalse(station.is_listed)
        self.assertIsNone(station.verified_at)
        response = self.client.get(reverse("integrations:broadcast_directory"))
        self.assertNotContains(response, "Review Station")



class PartnerNetworkTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="partner-staff", email="partner-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_global_trade_supervisor(self.staff)

    def test_public_directory_only_shows_verified_and_published_organisations(self):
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
        response = self.client.post(reverse("integrations:partner_network"), {
            "contact_name": "A Partner", "email": "not-an-email",
            "organisation_name": "Example Organisation", "country": "Uganda",
            "partnership_type": "unknown", "message": "Proposal",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(PartnershipEnquiry.objects.count(), 0)

    def test_honeypot_submission_is_not_saved(self):
        response = self.client.post(reverse("integrations:partner_network"), {
            "company_website": "spam.example", "contact_name": "Bot",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PartnershipEnquiry.objects.count(), 0)

    def test_ordinary_staff_cannot_read_private_partnership_enquiries(self):
        ordinary = get_user_model().objects.create_user(
            username="unscoped-trade-staff",
            email="unscoped-trade-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(ordinary)
        self.assertEqual(
            self.client.get(reverse("integrations:partnership_enquiries")).status_code,
            403,
        )

    def test_staff_can_review_enquiries_but_customers_cannot(self):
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
        partner = PartnerOrganisation.objects.create(name="Test Partner", status="verified", is_public=True)
        partner.status = PartnerOrganisation.Status.SUSPENDED
        partner.save()
        partner.refresh_from_db()
        self.assertFalse(partner.is_public)
        self.assertIsNone(partner.verified_at)


class TradeOpportunityTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="trade-staff", email="trade-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_global_trade_supervisor(self.staff)
        self.customer = get_user_model().objects.create_user(
            username="trade-customer", email="trade-customer@example.test",
            password="Strong-test-password-123",
        )

    def create_opportunity(self, **overrides):
        values = {
            "title": "Ugandan coffee export enquiry",
            "kind": TradeOpportunity.Kind.EXPORT,
            "product_or_sector": "Coffee",
            "origin_country": "Uganda",
            "destination_country": "United Arab Emirates",
            "summary": "Public summary for a potential coffee export opportunity.",
            "description": "Details are reviewed by ETG before publication.",
            "contact_email": "private-trade@example.test",
            "status": TradeOpportunity.Status.PUBLISHED,
            "is_public": True,
        }
        values.update(overrides)
        return TradeOpportunity.objects.create(**values)

    def test_public_page_shows_only_published_public_opportunities(self):
        self.create_opportunity()
        self.create_opportunity(
            title="Draft beans", status=TradeOpportunity.Status.DRAFT,
            is_public=False,
        )
        self.create_opportunity(
            title="Private published lead", is_public=False,
        )
        response = self.client.get(reverse("integrations:trade_opportunities"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ugandan coffee export enquiry")
        self.assertNotContains(response, "Draft beans")
        self.assertNotContains(response, "Private published lead")
        self.assertNotContains(response, "private-trade@example.test")

    def test_trade_enquiry_is_saved_as_new_and_linked_to_public_opportunity(self):
        opportunity = self.create_opportunity()
        response = self.client.post(reverse("integrations:trade_opportunities"), {
            "opportunity": str(opportunity.pk), "contact_name": "Buyer Contact",
            "email": "buyer@example.test", "organisation_name": "Buyer Ltd",
            "country": "United Arab Emirates", "enquiry_type": "import",
            "message": "Please provide more information.",
        })
        self.assertEqual(response.status_code, 302)
        enquiry = TradeEnquiry.objects.get()
        self.assertEqual(enquiry.status, TradeEnquiry.Status.NEW)
        self.assertEqual(enquiry.opportunity, opportunity)
        self.assertEqual(enquiry.enquiry_type, TradeOpportunity.Kind.EXPORT)

    def test_invalid_trade_enquiry_is_not_saved(self):
        response = self.client.post(reverse("integrations:trade_opportunities"), {
            "contact_name": "Buyer", "email": "invalid", "country": "Uganda",
            "enquiry_type": "unknown", "message": "Hello",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TradeEnquiry.objects.count(), 0)

    def test_honeypot_trade_submission_is_not_saved(self):
        response = self.client.post(reverse("integrations:trade_opportunities"), {
            "company_website": "spam.example",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TradeEnquiry.objects.count(), 0)

    def test_non_staff_cannot_access_trade_enquiry_review(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("integrations:trade_enquiries")).status_code, 302)

    def test_staff_can_review_trade_enquiries(self):
        enquiry = TradeEnquiry.objects.create(
            contact_name="Buyer", email="buyer@example.test",
            country="Uganda", enquiry_type=TradeOpportunity.Kind.IMPORT,
            message="Looking for a supplier.",
        )
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("integrations:trade_enquiries")).status_code, 200)
        response = self.client.post(
            reverse("integrations:update_trade_enquiry", args=[enquiry.pk]),
            {"status": TradeEnquiry.Status.QUALIFIED},
        )
        self.assertEqual(response.status_code, 302)
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, TradeEnquiry.Status.QUALIFIED)
        self.assertEqual(enquiry.reviewed_by, self.staff)



class TradePartyAndComplianceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="trade-review-staff", email="trade-review-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_global_trade_supervisor(self.staff)
        self.customer = User.objects.create_user(
            username="trade-review-customer", email="trade-review-customer@example.test",
            password="Strong-test-password-123",
        )

    def create_opportunity(self):
        return TradeOpportunity.objects.create(
            title="Test import opportunity", kind=TradeOpportunity.Kind.IMPORT,
            product_or_sector="Solar equipment", origin_country="China",
            destination_country="Uganda", summary="A test opportunity",
            description="Internal test opportunity",
        )

    def test_public_party_application_is_pending_and_not_public(self):
        response = self.client.post(reverse("integrations:trade_party_apply"), {
            "contact_name": "Supplier Contact", "contact_email": "supplier@example.test",
            "organisation_name": "Example Solar Ltd", "country": "Uganda",
            "party_type": "supplier", "sector": "Solar energy",
            "website_url": "https://example.test",
            "public_description": "A solar equipment supplier.",
        })
        self.assertEqual(response.status_code, 302)
        profile = TradePartyProfile.objects.get()
        self.assertEqual(profile.verification_status, TradePartyProfile.VerificationStatus.PENDING)
        self.assertFalse(profile.is_public)

    def test_invalid_party_application_is_not_saved(self):
        response = self.client.post(reverse("integrations:trade_party_apply"), {
            "contact_name": "Supplier Contact", "contact_email": "invalid",
            "organisation_name": "Example Solar Ltd", "country": "Uganda",
            "party_type": "unknown", "sector": "Solar energy",
            "public_description": "A solar equipment supplier.",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TradePartyProfile.objects.count(), 0)

    def test_party_directory_only_shows_verified_public_profiles(self):
        TradePartyProfile.objects.create(
            contact_name="Private Contact", contact_email="private@example.test",
            organisation_name="Private Pending Ltd", country="Uganda",
            party_type="supplier", sector="Energy",
            public_description="Pending profile.",
        )
        verified = TradePartyProfile.objects.create(
            contact_name="Public Contact", contact_email="secret@example.test",
            organisation_name="Verified Solar Ltd", country="Uganda",
            party_type="supplier", sector="Solar",
            public_description="Public approved description.",
            verification_status=TradePartyProfile.VerificationStatus.VERIFIED,
            is_public=True,
        )
        response = self.client.get(reverse("integrations:trade_party_directory"))
        self.assertContains(response, "Verified Solar Ltd")
        self.assertNotContains(response, "Private Pending Ltd")
        self.assertNotContains(response, "secret@example.test")
        self.assertIsNotNone(verified.verified_at)

    def test_non_staff_cannot_review_party_applications(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("integrations:trade_party_reviews")).status_code, 302)

    def test_staff_can_verify_and_publish_party_and_audit_review(self):
        profile = TradePartyProfile.objects.create(
            contact_name="Supplier Contact", contact_email="supplier@example.test",
            organisation_name="Review Solar Ltd", country="Uganda",
            party_type="supplier", sector="Solar",
            public_description="Solar supplier.",
        )
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("integrations:trade_party_reviews")).status_code, 200)
        response = self.client.post(reverse("integrations:update_trade_party", args=[profile.pk]), {
            "verification_status": "verified", "is_public": "on",
            "private_review_note": "Reviewed using internal checklist.",
        })
        self.assertEqual(response.status_code, 302)
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, TradePartyProfile.VerificationStatus.VERIFIED)
        self.assertTrue(profile.is_public)
        self.assertEqual(profile.reviewed_by, self.staff)
        self.assertIsNotNone(profile.verified_at)

    def test_non_verified_party_cannot_be_public(self):
        profile = TradePartyProfile.objects.create(
            contact_name="Supplier Contact", contact_email="supplier@example.test",
            organisation_name="Suspended Solar Ltd", country="Uganda",
            party_type="supplier", sector="Solar",
            public_description="Solar supplier.",
            verification_status=TradePartyProfile.VerificationStatus.SUSPENDED,
            is_public=True,
        )
        self.assertFalse(profile.is_public)
        self.assertIsNone(profile.verified_at)

    def test_staff_can_create_and_update_internal_compliance_review(self):
        opportunity = self.create_opportunity()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("integrations:trade_compliance_reviews")).status_code, 200)
        response = self.client.post(reverse("integrations:create_trade_compliance_review"), {
            "opportunity": opportunity.pk,
        })
        self.assertEqual(response.status_code, 302)
        review = TradeComplianceReview.objects.get(opportunity=opportunity)
        response = self.client.post(reverse("integrations:update_trade_compliance_review", args=[review.pk]), {
            "status": "action_required",
            "origin_country_checks": "Confirm applicable export controls with qualified adviser.",
            "destination_country_checks": "Confirm Uganda import requirements with competent authority.",
            "document_checklist": "Commercial invoice; certificate of origin reference pending.",
            "internal_notes": "Internal review only.",
        })
        self.assertEqual(response.status_code, 302)
        review.refresh_from_db()
        self.assertEqual(review.status, TradeComplianceReview.Status.ACTION_REQUIRED)
        self.assertEqual(review.reviewed_by, self.staff)
        self.assertIsNotNone(review.reviewed_at)

    def test_customer_cannot_access_compliance_register(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("integrations:trade_compliance_reviews")).status_code, 302)



class TradeEvidenceRegisterTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="evidence-staff", email="evidence-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_global_trade_supervisor(self.staff)
        self.customer = User.objects.create_user(
            username="evidence-customer", email="evidence-customer@example.test",
            password="Strong-test-password-123",
        )
        opportunity = TradeOpportunity.objects.create(
            title="Evidence test export", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Evidence test",
            description="Evidence test opportunity",
        )
        self.review = TradeComplianceReview.objects.create(opportunity=opportunity)

    def evidence_payload(self, **overrides):
        payload = {
            "compliance_review": str(self.review.pk),
            "document_type": TradeEvidenceRecord.DocumentType.CERTIFICATE_OF_ORIGIN,
            "title": "Certificate of origin reference",
            "issuing_country": "Uganda",
            "reference_number": "COO-2026-001",
            "storage_backend": "private-trade-vault",
            "private_object_key": "trade/evidence/coo-2026-001",
            "sha256_checksum": "a" * 64,
            "content_type": "application/pdf",
            "file_size_bytes": "1024",
        }
        payload.update(overrides)
        return payload

    def test_customer_cannot_access_evidence_register(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("integrations:trade_evidence_register")).status_code, 302)

    def test_staff_can_record_private_evidence_metadata(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("integrations:trade_evidence_register")).status_code, 200)
        response = self.client.post(reverse("integrations:create_trade_evidence_record"), self.evidence_payload())
        self.assertEqual(response.status_code, 302)
        record = TradeEvidenceRecord.objects.get()
        self.assertEqual(record.recorded_by, self.staff)
        self.assertEqual(record.review_status, TradeEvidenceRecord.ReviewStatus.PENDING)
        self.assertEqual(record.private_object_key, "trade/evidence/coo-2026-001")

    def test_rejects_public_urls_and_invalid_checksums(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("integrations:create_trade_evidence_record"),
            self.evidence_payload(private_object_key="https://public.example/file.pdf"),
        )
        self.assertEqual(response.status_code, 302)
        response = self.client.post(
            reverse("integrations:create_trade_evidence_record"),
            self.evidence_payload(private_object_key="trade/../../secret", sha256_checksum="invalid"),
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TradeEvidenceRecord.objects.count(), 0)

    def test_staff_can_review_evidence_and_record_reviewer(self):
        record = TradeEvidenceRecord.objects.create(
            compliance_review=self.review,
            document_type=TradeEvidenceRecord.DocumentType.COMMERCIAL_INVOICE,
            title="Invoice metadata",
            reference_number="INV-001",
        )
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("integrations:update_trade_evidence_record", args=[record.pk]),
            {"review_status": TradeEvidenceRecord.ReviewStatus.REPLACEMENT, "private_review_note": "Please provide a clearer copy."},
        )
        self.assertEqual(response.status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.review_status, TradeEvidenceRecord.ReviewStatus.REPLACEMENT)
        self.assertEqual(record.reviewed_by, self.staff)
        self.assertIsNotNone(record.reviewed_at)



class PrivateTradeStorageVerificationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="storage-staff", email="storage-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        grant_global_trade_supervisor(self.staff)
        self.customer = User.objects.create_user(
            username="storage-customer", email="storage-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(self.staff)

    def private_bucket_client(self, *, public_block=True, encryption="AES256", kms_key=None):
        client = Mock()
        client.head_bucket.return_value = {}
        client.get_public_access_block.return_value = {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": public_block,
                "IgnorePublicAcls": public_block,
                "BlockPublicPolicy": public_block,
                "RestrictPublicBuckets": public_block,
            }
        }
        client.get_bucket_ownership_controls.return_value = {
            "OwnershipControls": {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}
        }
        encryption_rule = {"SSEAlgorithm": encryption}
        if kms_key:
            encryption_rule["KMSMasterKeyID"] = kms_key
        client.get_bucket_encryption.return_value = {
            "ServerSideEncryptionConfiguration": {
                "Rules": [{"ApplyServerSideEncryptionByDefault": encryption_rule}]
            }
        }
        return client

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=False,
        ETG_TRADE_STORAGE_BUCKET="",
        ETG_TRADE_STORAGE_REGION="",
        ETG_TRADE_STORAGE_ENDPOINT_URL="",
    )
    def test_storage_disabled_fails_closed_without_provider_calls(self):
        client = Mock()
        result = verify_private_trade_storage(client=client)
        self.assertFalse(result["ready"])
        self.assertFalse(result["enabled"])
        client.head_bucket.assert_not_called()

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_STORAGE_BUCKET="etg-private-trade-test",
        ETG_TRADE_STORAGE_REGION="af-south-1",
        ETG_TRADE_STORAGE_ENDPOINT_URL="",
        ETG_TRADE_STORAGE_KMS_KEY_ID="",
    )
    def test_provider_errors_are_not_exposed(self):
        client = self.private_bucket_client()
        client.head_bucket.side_effect = Exception("sensitive provider credential detail")
        result = verify_private_trade_storage(client=client)
        self.assertFalse(result["ready"])
        self.assertNotIn("sensitive provider credential detail", result["message"])

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_STORAGE_BUCKET="etg-private-trade-test",
        ETG_TRADE_STORAGE_REGION="af-south-1",
        ETG_TRADE_STORAGE_ENDPOINT_URL="",
        ETG_TRADE_STORAGE_KMS_KEY_ID="",
    )
    def test_private_encrypted_bucket_passes_all_controls(self):
        result = verify_private_trade_storage(client=self.private_bucket_client())
        self.assertTrue(result["ready"])
        self.assertTrue(all(result["checks"].values()))

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_STORAGE_BUCKET="etg-private-trade-test",
        ETG_TRADE_STORAGE_REGION="af-south-1",
        ETG_TRADE_STORAGE_ENDPOINT_URL="",
        ETG_TRADE_STORAGE_KMS_KEY_ID="",
    )
    def test_public_bucket_control_failure_blocks_readiness(self):
        result = verify_private_trade_storage(client=self.private_bucket_client(public_block=False))
        self.assertFalse(result["ready"])
        self.assertFalse(result["checks"]["public_access_block"])

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_STORAGE_BUCKET="etg-private-trade-test",
        ETG_TRADE_STORAGE_REGION="af-south-1",
        ETG_TRADE_STORAGE_ENDPOINT_URL="",
        ETG_TRADE_STORAGE_KMS_KEY_ID="alias/etg-trade-kms",
    )
    def test_configured_kms_key_must_match_bucket_encryption(self):
        result = verify_private_trade_storage(
            client=self.private_bucket_client(encryption="aws:kms", kms_key="alias/wrong-key")
        )
        self.assertFalse(result["ready"])
        self.assertFalse(result["checks"]["encryption_at_rest"])

    @override_settings(
        ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_STORAGE_BUCKET="etg-private-trade-test",
        ETG_TRADE_STORAGE_REGION="af-south-1",
        ETG_TRADE_STORAGE_ENDPOINT_URL="http://storage.example.test",
    )
    def test_non_https_custom_endpoint_is_rejected(self):
        result = verify_private_trade_storage(client=Mock())
        self.assertFalse(result["ready"])
        self.assertFalse(result["endpoint_valid"])

    def test_staff_can_trigger_storage_check_but_customer_cannot(self):
        with patch("integrations.views.verify_private_trade_storage", return_value={
            "ready": False, "message": "Storage is not approved."
        }) as verify:
            response = self.client.post(reverse("integrations:verify_trade_storage"))
        self.assertEqual(response.status_code, 302)
        verify.assert_called_once_with()
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(reverse("integrations:verify_trade_storage")).status_code, 302)



class TradeEvidenceMalwareGateTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="scan-reviewer", email="scan-reviewer@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        trade_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:global-trade:supervisor",
        )
        self.staff.groups.add(trade_group)
        opportunity = TradeOpportunity.objects.create(
            title="Malware gate test", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Scan test",
            description="Malware gate test opportunity",
        )
        review = TradeComplianceReview.objects.create(opportunity=opportunity)
        self.evidence = TradeEvidenceRecord.objects.create(
            compliance_review=review,
            document_type=TradeEvidenceRecord.DocumentType.CONTRACT,
            title="Test contract metadata",
        )
        self.client.force_login(self.staff)

    def test_evidence_cannot_be_accepted_before_clean_scan(self):
        response = self.client.post(
            reverse("integrations:update_trade_evidence_record", args=[self.evidence.pk]),
            {"review_status": TradeEvidenceRecord.ReviewStatus.ACCEPTED, "private_review_note": "Looks okay"},
        )
        self.assertEqual(response.status_code, 302)
        self.evidence.refresh_from_db()
        self.assertEqual(self.evidence.review_status, TradeEvidenceRecord.ReviewStatus.PENDING)
        self.assertEqual(self.evidence.scan_status, TradeEvidenceRecord.ScanStatus.NOT_SCANNED)

    def test_trusted_clean_scan_allows_later_staff_acceptance(self):
        record_trusted_scan_result(
            self.evidence,
            outcome=TradeEvidenceRecord.ScanStatus.CLEAN,
            scanner_name="ETG-Test-Scanner",
            scan_reference="scan-job-0001",
        )
        self.evidence.refresh_from_db()
        self.assertEqual(self.evidence.scan_status, TradeEvidenceRecord.ScanStatus.CLEAN)
        self.assertIsNotNone(self.evidence.scanned_at)
        event = TradeEvidenceScanEvent.objects.get(evidence=self.evidence)
        self.assertEqual(event.outcome, TradeEvidenceRecord.ScanStatus.CLEAN)
        self.assertEqual(event.scan_reference, "scan-job-0001")
        response = self.client.post(
            reverse("integrations:update_trade_evidence_record", args=[self.evidence.pk]),
            {"review_status": TradeEvidenceRecord.ReviewStatus.ACCEPTED, "private_review_note": "Scanner cleared; staff reviewed."},
        )
        self.assertEqual(response.status_code, 302)
        self.evidence.refresh_from_db()
        self.assertEqual(self.evidence.review_status, TradeEvidenceRecord.ReviewStatus.ACCEPTED)

    def test_infected_scan_cannot_leave_evidence_accepted(self):
        self.evidence.scan_status = TradeEvidenceRecord.ScanStatus.CLEAN
        self.evidence.review_status = TradeEvidenceRecord.ReviewStatus.ACCEPTED
        self.evidence.save()
        record_trusted_scan_result(
            self.evidence,
            outcome=TradeEvidenceRecord.ScanStatus.INFECTED,
            scanner_name="ETG-Test-Scanner",
            scan_reference="scan-job-0002",
        )
        self.evidence.refresh_from_db()
        self.assertEqual(self.evidence.scan_status, TradeEvidenceRecord.ScanStatus.INFECTED)
        self.assertEqual(self.evidence.review_status, TradeEvidenceRecord.ReviewStatus.PENDING)

    def test_scan_result_requires_scanner_identity_and_reference(self):
        with self.assertRaises(ValidationError):
            record_trusted_scan_result(
                self.evidence,
                outcome=TradeEvidenceRecord.ScanStatus.CLEAN,
                scanner_name="",
                scan_reference="",
            )



class TradeEvidenceScanAuditTests(TestCase):
    def test_scan_events_are_append_only(self):
        User = get_user_model()
        opportunity = TradeOpportunity.objects.create(
            title="Scan audit immutability", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Audit test",
            description="Audit immutability test",
        )
        review = TradeComplianceReview.objects.create(opportunity=opportunity)
        evidence = TradeEvidenceRecord.objects.create(
            compliance_review=review,
            document_type=TradeEvidenceRecord.DocumentType.OTHER,
            title="Audit evidence",
        )
        record_trusted_scan_result(
            evidence,
            outcome=TradeEvidenceRecord.ScanStatus.CLEAN,
            scanner_name="ETG-Scanner",
            scan_reference="immutable-001",
        )
        event = TradeEvidenceScanEvent.objects.get(evidence=evidence)
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()
        self.assertEqual(TradeEvidenceScanEvent.objects.filter(evidence=evidence).count(), 1)



class ClamAVScannerProtocolTests(TestCase):
    def fake_connection(self, response):
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.recv.side_effect = [response]
        return connection

    @patch("integrations.clamav_scanner.socket.create_connection")
    def test_clean_scan_streams_bytes_and_returns_checksum(self, connect):
        import hashlib
        connection = self.fake_connection(b"stream: OK\0")
        connect.return_value = connection
        payload = b"safe trade evidence"
        scanner = ClamAVScanner(host="clamav.internal", max_bytes=1024)
        result = scanner.scan_stream(BytesIO(payload))
        self.assertEqual(result["outcome"], "clean")
        self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(result["size"], len(payload))
        self.assertIn(b"INSTREAM\0", [call.args[0] for call in connection.sendall.call_args_list])

    @patch("integrations.clamav_scanner.socket.create_connection")
    def test_infected_scan_is_distinguished(self, connect):
        connection = self.fake_connection(b"stream: Eicar-Test-Signature FOUND\0")
        connect.return_value = connection
        scanner = ClamAVScanner(host="clamav.internal", max_bytes=1024)
        result = scanner.scan_stream(BytesIO(b"malware test sample"))
        self.assertEqual(result["outcome"], "infected")

    @patch("integrations.clamav_scanner.socket.create_connection")
    def test_scanner_error_fails_closed(self, connect):
        connection = self.fake_connection(b"stream: scanner ERROR\0")
        connect.return_value = connection
        scanner = ClamAVScanner(host="clamav.internal", max_bytes=1024)
        with self.assertRaises(MalwareScanError):
            scanner.scan_stream(BytesIO(b"unknown"))

    @patch("integrations.clamav_scanner.socket.create_connection")
    def test_oversized_stream_is_rejected(self, connect):
        connection = self.fake_connection(b"stream: OK\0")
        connect.return_value = connection
        scanner = ClamAVScanner(host="clamav.internal", max_bytes=3)
        with self.assertRaises(MalwareScanError):
            scanner.scan_stream(BytesIO(b"four"))

    def test_invalid_scanner_host_is_rejected(self):
        with self.assertRaises(MalwareScanError):
            ClamAVScanner(host="https://attacker.example/path")



class TradeScanWorkerSafetyTests(TestCase):
    def make_evidence(self, **kwargs):
        opportunity = TradeOpportunity.objects.create(
            title="Worker safety test", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Worker test",
            description="Worker safety test opportunity",
        )
        review = TradeComplianceReview.objects.create(opportunity=opportunity)
        defaults = {
            "compliance_review": review,
            "document_type": TradeEvidenceRecord.DocumentType.OTHER,
            "title": "Quarantine test metadata",
        }
        defaults.update(kwargs)
        return TradeEvidenceRecord.objects.create(**defaults)

    @override_settings(ETG_TRADE_SCAN_ENABLED=False)
    def test_worker_refuses_to_start_when_disabled(self):
        with self.assertRaises(CommandError):
            TradeScanWorkerCommand().handle()

    def test_worker_claim_marks_record_scanning_and_resets_acceptance(self):
        from django.utils import timezone
        record = self.make_evidence(
            scan_status=TradeEvidenceRecord.ScanStatus.QUEUED,
            review_status=TradeEvidenceRecord.ReviewStatus.ACCEPTED,
            reviewed_at=timezone.now(),
        )
        worker = TradeScanWorkerCommand()
        claimed = worker._claim_next()
        self.assertEqual(claimed, record.pk)
        record.refresh_from_db()
        self.assertEqual(record.scan_status, TradeEvidenceRecord.ScanStatus.SCANNING)
        self.assertEqual(record.review_status, TradeEvidenceRecord.ReviewStatus.PENDING)
        self.assertIsNone(record.reviewed_at)
        self.assertIsNotNone(record.scan_started_at)

    def test_worker_rejects_objects_outside_quarantine_backend(self):
        record = self.make_evidence(
            storage_backend="public-bucket",
            private_object_key="documents/test.pdf",
            sha256_checksum="a" * 64,
            file_size_bytes=12,
            scan_status=TradeEvidenceRecord.ScanStatus.SCANNING,
        )
        worker = TradeScanWorkerCommand()
        storage = Mock()
        scanner = Mock()
        worker._scan_one(record.pk, scanner, storage)
        record.refresh_from_db()
        self.assertEqual(record.scan_status, TradeEvidenceRecord.ScanStatus.ERROR)
        storage.get_object.assert_not_called()
        scanner.scan_stream.assert_not_called()



class ClamAVHealthCheckTests(TestCase):
    @patch("integrations.clamav_scanner.socket.create_connection")
    def test_daemon_ping_must_return_pong(self, connect):
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.recv.return_value = b"PONG\0"
        connect.return_value = connection
        scanner = ClamAVScanner(host="clamav.internal")
        self.assertTrue(scanner.ping())
        connection.sendall.assert_called_once_with(b"PING\0")

    @patch("integrations.clamav_scanner.socket.create_connection")
    def test_daemon_ping_failure_fails_closed(self, connect):
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.recv.return_value = b"NOT-PONG\0"
        connect.return_value = connection
        scanner = ClamAVScanner(host="clamav.internal")
        with self.assertRaises(MalwareScanError):
            scanner.ping()


class GeneralMediaQuarantineModelTests(TestCase):
    def setUp(self):
        from .models import GeneralMediaAsset
        self.model = GeneralMediaAsset
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/7f3a9c2d/file",
            sha256_checksum="a" * 64,
            content_type="image/png",
            file_size_bytes=128,
        )

    def test_new_asset_starts_private_and_pending(self):
        self.assertEqual(self.asset.processing_status, self.model.ProcessingStatus.QUARANTINED)
        self.assertEqual(self.asset.moderation_status, self.model.ModerationStatus.PENDING)
        self.assertEqual(self.asset.scan_events.count(), 0)

    def test_object_key_must_be_inside_private_quarantine_prefix(self):
        self.asset.private_object_key = "https://example.test/public/file.png"
        with self.assertRaises(ValidationError):
            self.asset.full_clean()
        self.asset.private_object_key = "media-quarantine/../public/file.png"
        with self.assertRaises(ValidationError):
            self.asset.full_clean()

    def test_moderation_cannot_approve_unscanned_asset(self):
        self.asset.moderation_status = self.model.ModerationStatus.APPROVED
        with self.assertRaises(ValidationError):
            self.asset.full_clean()

    def test_release_requires_clean_scan_approval_and_timestamp(self):
        from django.utils import timezone
        self.asset.processing_status = self.model.ProcessingStatus.RELEASED
        self.asset.moderation_status = self.model.ModerationStatus.APPROVED
        self.asset.released_at = timezone.now()
        with self.assertRaises(ValidationError):
            self.asset.full_clean()

    def test_scan_events_are_append_only(self):
        from .models import GeneralMediaScanEvent
        from django.utils import timezone
        event = GeneralMediaScanEvent.objects.create(
            asset=self.asset, scanner_name="ClamAV", scan_reference="scan-opaque-001",
            outcome=GeneralMediaScanEvent.Outcome.ERROR,
            sha256_checksum=self.asset.sha256_checksum,
            file_size_bytes=self.asset.file_size_bytes,
            completed_at=timezone.now(),
        )
        event.scan_reference = "changed"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()


class GeneralMediaScanResultServiceTests(TestCase):
    def setUp(self):
        from .models import GeneralMediaAsset
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/ab12/file",
            sha256_checksum="b" * 64,
            content_type="image/png",
            file_size_bytes=256,
            processing_status=GeneralMediaAsset.ProcessingStatus.SCANNING,
        )
        self.asset.refresh_from_db()

    def record(self, **overrides):
        from .general_media_scanning import record_trusted_general_media_scan_result
        values = {
            "outcome": "clean",
            "scanner_name": "ClamAV",
            "scan_reference": "opaque-scan-123",
            "sha256_checksum": self.asset.sha256_checksum,
            "file_size_bytes": self.asset.file_size_bytes,
        }
        values.update(overrides)
        return record_trusted_general_media_scan_result(self.asset, **values)

    def test_clean_result_requires_matching_checksum_and_size(self):
        from .models import GeneralMediaAsset, GeneralMediaScanEvent
        result = self.record()
        self.assertEqual(result.processing_status, GeneralMediaAsset.ProcessingStatus.CLEAN)
        self.assertEqual(result.moderation_status, GeneralMediaAsset.ModerationStatus.PENDING)
        self.assertEqual(result.scan_events.get().outcome, GeneralMediaScanEvent.Outcome.CLEAN)

    def test_checksum_mismatch_fails_closed_and_is_audited_as_error(self):
        from .models import GeneralMediaAsset, GeneralMediaScanEvent
        result = self.record(sha256_checksum="c" * 64)
        self.assertEqual(result.processing_status, GeneralMediaAsset.ProcessingStatus.ERROR)
        self.assertEqual(result.scan_events.get().outcome, GeneralMediaScanEvent.Outcome.ERROR)

    def test_size_mismatch_fails_closed(self):
        from .models import GeneralMediaAsset
        result = self.record(file_size_bytes=257)
        self.assertEqual(result.processing_status, GeneralMediaAsset.ProcessingStatus.ERROR)

    def test_infected_result_never_approves_moderation(self):
        from .models import GeneralMediaAsset, GeneralMediaScanEvent
        result = self.record(outcome=GeneralMediaScanEvent.Outcome.INFECTED)
        self.assertEqual(result.processing_status, GeneralMediaAsset.ProcessingStatus.INFECTED)
        self.assertEqual(result.moderation_status, GeneralMediaAsset.ModerationStatus.PENDING)

    def test_duplicate_result_cannot_overwrite_completed_scan(self):
        from django.core.exceptions import ValidationError
        self.record()
        with self.assertRaises(ValidationError):
            self.record(outcome="infected", scan_reference="replayed-result")
        self.assertEqual(self.asset.scan_events.count(), 1)


class GeneralMediaPrivateStorageTests(TestCase):
    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
        ETG_MEDIA_STORAGE_REGION="af-south-1",
        ETG_MEDIA_STORAGE_ENDPOINT_URL="",
        ETG_MEDIA_STORAGE_ACCESS_KEY_ID="",
        ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY="",
    )
    @patch("integrations.general_media_storage.verify_general_media_storage")
    def test_valid_image_is_streamed_to_private_quarantine_and_recorded(self, verify):
        from .general_media_storage import store_quarantined_general_media_upload
        from .models import GeneralMediaAsset
        verify.return_value = {"ready": True}
        client = Mock()
        uploaded = SimpleUploadedFile(
            "banner.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24,
            content_type="image/png",
        )
        asset = store_quarantined_general_media_upload(
            uploaded, asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            client=client,
        )
        self.assertEqual(asset.processing_status, GeneralMediaAsset.ProcessingStatus.QUEUED)
        self.assertEqual(asset.moderation_status, GeneralMediaAsset.ModerationStatus.PENDING)
        self.assertTrue(asset.private_object_key.startswith("media-quarantine/"))
        client.put_object.assert_called_once()
        self.assertEqual(client.put_object.call_args.kwargs["ContentDisposition"], "attachment")
        self.assertEqual(client.put_object.call_args.kwargs["ContentType"], "application/octet-stream")

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
        ETG_MEDIA_STORAGE_REGION="af-south-1",
        ETG_MEDIA_STORAGE_ENDPOINT_URL="",
        ETG_MEDIA_STORAGE_ACCESS_KEY_ID="",
        ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY="",
    )
    @patch("integrations.general_media_storage.verify_general_media_storage")
    def test_upload_fails_closed_when_bucket_controls_are_not_verified(self, verify):
        from .general_media_storage import GeneralMediaStorageError, store_quarantined_general_media_upload
        from .models import GeneralMediaAsset
        verify.return_value = {"ready": False}
        client = Mock()
        uploaded = SimpleUploadedFile("banner.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
        with self.assertRaises(GeneralMediaStorageError):
            store_quarantined_general_media_upload(
                uploaded, asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
                client=client,
            )
        client.put_object.assert_not_called()
        self.assertEqual(GeneralMediaAsset.objects.count(), 0)

    @override_settings(ETG_MEDIA_STORAGE_ENABLED=False)
    def test_upload_is_disabled_by_default(self):
        from .general_media_storage import GeneralMediaStorageError, store_quarantined_general_media_upload
        from .models import GeneralMediaAsset
        uploaded = SimpleUploadedFile("banner.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
        with self.assertRaises(GeneralMediaStorageError):
            store_quarantined_general_media_upload(
                uploaded, asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            )
        self.assertEqual(GeneralMediaAsset.objects.count(), 0)

    def test_content_type_comes_from_file_signature_not_filename(self):
        from .general_media_storage import GeneralMediaStorageError, detect_media_content_type
        self.assertEqual(detect_media_content_type(b"\x89PNG\r\n\x1a\n" + b"1234"), "image/png")
        with self.assertRaises(GeneralMediaStorageError):
            detect_media_content_type(b"this is not an image")


class GeneralMediaScanWorkerTests(TestCase):
    def make_asset(self, **overrides):
        from .models import GeneralMediaAsset
        values = {
            "asset_type": GeneralMediaAsset.AssetType.AD_BANNER,
            "storage_backend": "s3-media-quarantine",
            "private_object_key": "media-quarantine/worker-test/banner",
            "sha256_checksum": "d" * 64,
            "content_type": "image/png",
            "file_size_bytes": 64,
            "processing_status": GeneralMediaAsset.ProcessingStatus.QUEUED,
        }
        values.update(overrides)
        return GeneralMediaAsset.objects.create(**values)

    def test_worker_refuses_to_start_when_scanning_is_disabled(self):
        from .management.commands.process_general_media_scans import Command
        with override_settings(ETG_MEDIA_SCAN_ENABLED=False):
            with self.assertRaises(CommandError):
                Command().handle()

    def test_claim_marks_only_one_asset_scanning_and_increments_attempts(self):
        from .management.commands.process_general_media_scans import Command
        from .models import GeneralMediaAsset
        first = self.make_asset()
        second = self.make_asset(private_object_key="media-quarantine/worker-test/second")
        command = Command()
        claimed = command._claim_next()
        self.assertEqual(claimed, first.pk)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.processing_status, GeneralMediaAsset.ProcessingStatus.SCANNING)
        self.assertEqual(first.scan_attempts, 1)
        self.assertEqual(second.processing_status, GeneralMediaAsset.ProcessingStatus.QUEUED)

    def test_worker_records_clean_scan_but_does_not_approve(self):
        from io import BytesIO
        from .management.commands.process_general_media_scans import Command
        from .models import GeneralMediaAsset, GeneralMediaScanEvent
        asset = self.make_asset(processing_status=GeneralMediaAsset.ProcessingStatus.SCANNING)
        scanner = Mock()
        scanner.scan_stream.return_value = {"outcome": "clean", "sha256": asset.sha256_checksum, "size": asset.file_size_bytes}
        storage = Mock()
        storage.get_object.return_value = {"ContentLength": asset.file_size_bytes, "Body": BytesIO(b"x" * asset.file_size_bytes)}
        with override_settings(ETG_MEDIA_SCAN_MAX_BYTES=1000, ETG_MEDIA_STORAGE_BUCKET="private-test"):
            Command()._scan_one(asset.pk, scanner, storage)
        asset.refresh_from_db()
        self.assertEqual(asset.processing_status, GeneralMediaAsset.ProcessingStatus.CLEAN)
        self.assertEqual(asset.moderation_status, GeneralMediaAsset.ModerationStatus.PENDING)
        self.assertEqual(asset.scan_events.get().outcome, GeneralMediaScanEvent.Outcome.CLEAN)

    def test_worker_scanner_failure_records_error_not_clean(self):
        from io import BytesIO
        from .management.commands.process_general_media_scans import Command
        from .models import GeneralMediaAsset, GeneralMediaScanEvent
        asset = self.make_asset(processing_status=GeneralMediaAsset.ProcessingStatus.SCANNING)
        scanner = Mock()
        scanner.scan_stream.side_effect = MalwareScanError("scanner unavailable")
        storage = Mock()
        storage.get_object.return_value = {"ContentLength": asset.file_size_bytes, "Body": BytesIO(b"x" * asset.file_size_bytes)}
        with override_settings(ETG_MEDIA_SCAN_MAX_BYTES=1000, ETG_MEDIA_STORAGE_BUCKET="private-test"):
            Command()._scan_one(asset.pk, scanner, storage)
        asset.refresh_from_db()
        self.assertEqual(asset.processing_status, GeneralMediaAsset.ProcessingStatus.ERROR)
        self.assertEqual(asset.scan_events.get().outcome, GeneralMediaScanEvent.Outcome.ERROR)

    @override_settings(ETG_MEDIA_SCAN_MAX_ATTEMPTS=3)
    def test_stale_asset_after_max_attempts_is_closed_as_error(self):
        from datetime import timedelta
        from django.utils import timezone
        from .management.commands.process_general_media_scans import Command
        from .models import GeneralMediaAsset, GeneralMediaScanEvent
        asset = self.make_asset(
            processing_status=GeneralMediaAsset.ProcessingStatus.SCANNING,
            scan_attempts=3,
            scan_started_at=timezone.now() - timedelta(minutes=11),
        )
        Command()._recover_stale_scans()
        asset.refresh_from_db()
        self.assertEqual(asset.processing_status, GeneralMediaAsset.ProcessingStatus.ERROR)
        self.assertEqual(asset.scan_events.get().outcome, GeneralMediaScanEvent.Outcome.ERROR)


class GeneralMediaModerationServiceTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from .models import GeneralMediaAsset
        from django.contrib.auth.models import Group
        self.staff = get_user_model().objects.create_user(
            username="media-moderator", email="media-moderator@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:media:supervisor"))
        self.ordinary_staff = get_user_model().objects.create_user(
            username="media-ordinary-staff", email="media-ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.customer = get_user_model().objects.create_user(
            username="media-customer", email="media-customer@example.test",
            password="Strong-test-password-123",
        )
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/moderation-test/banner",
            sha256_checksum="e" * 64,
            content_type="image/png",
            file_size_bytes=128,
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            scanned_at=timezone.now(),
        )

    def test_only_media_supervisors_can_approve_clean_media(self):
        from django.core.exceptions import PermissionDenied
        from .general_media_moderation import moderate_general_media_asset
        with self.assertRaises(PermissionDenied):
            moderate_general_media_asset(self.asset.pk, actor=self.customer, decision="approve")
        with self.assertRaises(PermissionDenied):
            moderate_general_media_asset(self.asset.pk, actor=self.ordinary_staff, decision="approve")
        result = moderate_general_media_asset(self.asset.pk, actor=self.staff, decision="approve")
        self.assertEqual(result.moderation_status, "approved")
        self.assertEqual(result.processing_status, "clean")
        self.assertEqual(result.moderation_events.get().action, "approved")

    def test_approval_before_clean_scan_is_rejected(self):
        from django.core.exceptions import ValidationError
        from .general_media_moderation import moderate_general_media_asset
        self.asset.processing_status = "queued"
        self.asset.scanned_at = None
        self.asset.save(update_fields=("processing_status", "scanned_at"))
        with self.assertRaises(ValidationError):
            moderate_general_media_asset(self.asset.pk, actor=self.staff, decision="approve")
        self.assertEqual(self.asset.moderation_events.count(), 0)

    def test_rejection_requires_reason_and_is_audited(self):
        from django.core.exceptions import ValidationError
        from .general_media_moderation import moderate_general_media_asset
        from .models import GeneralMediaAsset
        with self.assertRaises(ValidationError):
            moderate_general_media_asset(self.asset.pk, actor=self.staff, decision="reject", note="no")
        result = moderate_general_media_asset(self.asset.pk, actor=self.staff, decision="reject", note="Brand policy violation")
        self.assertEqual(result.processing_status, GeneralMediaAsset.ProcessingStatus.REJECTED)
        self.assertEqual(result.moderation_status, GeneralMediaAsset.ModerationStatus.REJECTED)
        self.assertEqual(result.moderation_events.get().action, "rejected")

    def test_release_requires_clean_scan_and_approval_and_is_audited(self):
        from .general_media_moderation import moderate_general_media_asset, release_approved_general_media_asset
        from .models import GeneralMediaAsset
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            release_approved_general_media_asset(self.asset.pk, actor=self.staff)
        moderate_general_media_asset(self.asset.pk, actor=self.staff, decision="approve", note="Creative reviewed")
        result = release_approved_general_media_asset(self.asset.pk, actor=self.staff, note="Approved for delivery")
        self.assertEqual(result.processing_status, GeneralMediaAsset.ProcessingStatus.RELEASED)
        self.assertIsNotNone(result.released_at)
        self.assertEqual(result.moderation_events.count(), 2)
        self.assertEqual(result.moderation_events.first().action, "released")

    def test_moderation_audit_events_are_append_only(self):
        from .general_media_moderation import moderate_general_media_asset
        from django.core.exceptions import ValidationError
        moderate_general_media_asset(self.asset.pk, actor=self.staff, decision="approve")
        event = self.asset.moderation_events.get()
        event.note = "tampered"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()


class GeneralMediaModerationCentreViewTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from .models import GeneralMediaAsset
        User = get_user_model()
        from django.contrib.auth.models import Group
        self.staff = User.objects.create_user(
            username="media-centre-staff", email="media-centre-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:media:supervisor"))
        self.ordinary_staff = User.objects.create_user(
            username="media-centre-ordinary-staff", email="media-centre-ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="media-centre-customer", email="media-centre-customer@example.test",
            password="Strong-test-password-123",
        )
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/private-object-key-must-not-leak",
            sha256_checksum="f" * 64,
            content_type="image/png",
            file_size_bytes=128,
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            scanned_at=timezone.now(),
        )

    def test_moderation_centre_requires_media_supervisor_access(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("general_media_moderation_center"))
        self.assertEqual(response.status_code, 403)

    def test_ordinary_staff_cannot_open_moderation_centre(self):
        self.client.force_login(self.ordinary_staff)
        response = self.client.get(reverse("general_media_moderation_center"))
        self.assertEqual(response.status_code, 403)

    def test_staff_screen_shows_safe_metadata_not_private_storage_details(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("general_media_moderation_center"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Media asset")
        self.assertContains(response, "Approve")
        self.assertNotContains(response, "private-object-key-must-not-leak")
        self.assertNotContains(response, "s3-media-quarantine")

    def test_staff_can_approve_clean_media_and_audit_decision(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("general_media_moderation_center"), {
            "asset_id": self.asset.pk, "action": "approve", "note": "Creative reviewed",
        })
        self.assertRedirects(response, reverse("general_media_moderation_center"))
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.moderation_status, "approved")
        self.assertEqual(self.asset.moderation_events.get().action, "approved")

    def test_release_requires_prior_approval(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("general_media_moderation_center"), {
            "asset_id": self.asset.pk, "action": "release", "note": "Release attempt",
        }, follow=True)
        self.assertContains(response, "Release requires a completed clean scan")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.processing_status, "clean")
        self.assertIsNone(self.asset.released_at)

    def test_staff_can_reject_with_reason_and_audit(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("general_media_moderation_center"), {
            "asset_id": self.asset.pk, "action": "reject", "note": "Brand policy violation",
        })
        self.assertEqual(response.status_code, 302)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.processing_status, "rejected")
        self.assertEqual(self.asset.moderation_events.get().action, "rejected")


class GeneralMediaModerationApiTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from .models import GeneralMediaAsset
        User = get_user_model()
        from django.contrib.auth.models import Group
        self.staff = User.objects.create_user(
            username="media-api-staff", email="media-api-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:media:supervisor"))
        self.ordinary_staff = User.objects.create_user(
            username="media-api-ordinary-staff", email="media-api-ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="media-api-customer", email="media-api-customer@example.test",
            password="Strong-test-password-123",
        )
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/api-private-key",
            sha256_checksum="a" * 64,
            content_type="image/png",
            file_size_bytes=96,
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            scanned_at=timezone.now(),
        )

    def test_queue_api_requires_staff_and_does_not_expose_private_key(self):
        self.client.force_login(self.customer)
        denied = self.client.get(reverse("general_media_moderation_api"))
        self.assertEqual(denied.status_code, 403)
        self.client.force_login(self.ordinary_staff)
        self.assertEqual(self.client.get(reverse("general_media_moderation_api")).status_code, 403)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("general_media_moderation_api"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private_object_key", response.json()["results"][0])
        self.assertNotIn("storage_backend", response.json()["results"][0])

    def test_queue_api_rejects_unbounded_or_invalid_limits(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("general_media_moderation_api") + "?limit=1000").status_code, 400)
        self.assertEqual(self.client.get(reverse("general_media_moderation_api") + "?limit=nope").status_code, 400)

    def test_action_api_approves_clean_asset_and_returns_minimal_state(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("general_media_moderation_action_api", args=[self.asset.pk]),
            {"action": "approve", "note": "Reviewed"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["moderation_status"], "approved")
        self.assertNotIn("private_object_key", response.json())

    def test_ordinary_staff_cannot_use_action_api(self):
        self.client.force_login(self.ordinary_staff)
        response = self.client.post(
            reverse("general_media_moderation_action_api", args=[self.asset.pk]),
            {"action": "approve", "note": "Unauthorised"},
        )
        self.assertEqual(response.status_code, 403)

    def test_customer_cannot_use_action_api(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("general_media_moderation_action_api", args=[self.asset.pk]),
            {"action": "approve"},
        )
        self.assertEqual(response.status_code, 403)


class GeneralMediaRetrievalServiceTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from .models import GeneralMediaAsset
        User = get_user_model()
        self.owner = User.objects.create_user(
            username="media-owner-retrieval", email="media-owner-retrieval@example.test",
            password="Strong-test-password-123",
        )
        self.other = User.objects.create_user(
            username="media-other-retrieval", email="media-other-retrieval@example.test",
            password="Strong-test-password-123",
        )
        from django.contrib.auth.models import Group
        self.staff = User.objects.create_user(
            username="media-staff-retrieval", email="media-staff-retrieval@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:media:supervisor"))
        self.ordinary_staff = User.objects.create_user(
            username="media-ordinary-staff-retrieval",
            email="media-ordinary-staff-retrieval@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        now = timezone.now()
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/released-private-object",
            sha256_checksum="b" * 64,
            content_type="image/png",
            file_size_bytes=7,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at=now, moderation_reviewed_at=now, released_at=now,
            owner=self.owner,
        )
        self.body = Mock()
        self.body.iter_chunks.return_value = [b"ETGDATA"]
        self.client_s3 = Mock()
        self.client_s3.get_public_access_block.return_value = {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True, "IgnorePublicAcls": True,
                "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
            }
        }
        self.client_s3.get_bucket_ownership_controls.return_value = {
            "OwnershipControls": {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}
        }
        self.client_s3.get_bucket_encryption.return_value = {
            "ServerSideEncryptionConfiguration": {"Rules": [
                {"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
            ]}
        }
        self.client_s3.head_object.return_value = {
            "ContentLength": 7, "Metadata": {"sha256": "b" * 64}, "ETag": '"etag"',
        }
        self.client_s3.get_object.return_value = {"Body": self.body}

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-media-test",
        ETG_MEDIA_STORAGE_REGION="af-south-1",
        ETG_MEDIA_STORAGE_ENDPOINT_URL="",
        ETG_MEDIA_STORAGE_ACCESS_KEY_ID="",
        ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY="",
    )
    def test_owner_can_retrieve_released_media_and_access_is_audited(self):
        from .general_media_retrieval import open_released_general_media_asset
        asset, body = open_released_general_media_asset(
            self.asset.pk, actor=self.owner, client=self.client_s3,
        )
        self.assertEqual(asset.pk, self.asset.pk)
        self.assertIs(body, self.body)
        self.assertEqual(self.asset.access_events.get().accessed_by, self.owner)
        self.client_s3.get_object.assert_called_once()

    def test_other_customer_cannot_retrieve_media(self):
        from django.core.exceptions import PermissionDenied
        from .general_media_retrieval import open_released_general_media_asset
        with self.assertRaises(PermissionDenied):
            open_released_general_media_asset(self.asset.pk, actor=self.other, client=self.client_s3)
        self.client_s3.get_object.assert_not_called()

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-media-test",
        ETG_MEDIA_STORAGE_REGION="af-south-1",
        ETG_MEDIA_STORAGE_ENDPOINT_URL="",
        ETG_MEDIA_STORAGE_ACCESS_KEY_ID="",
        ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY="",
    )
    def test_only_media_supervisors_not_ordinary_staff_can_retrieve_other_users_media(self):
        from django.core.exceptions import PermissionDenied
        from .general_media_retrieval import open_released_general_media_asset
        with self.assertRaises(PermissionDenied):
            open_released_general_media_asset(
                self.asset.pk, actor=self.ordinary_staff, client=self.client_s3,
            )
        self.client_s3.get_object.assert_not_called()
        asset, body = open_released_general_media_asset(
            self.asset.pk, actor=self.staff, client=self.client_s3,
        )
        self.assertEqual(asset.pk, self.asset.pk)
        self.assertIs(body, self.body)

    def test_unreleased_asset_is_denied_before_storage_access(self):
        from django.core.exceptions import PermissionDenied
        from .models import GeneralMediaAsset
        from .general_media_retrieval import open_released_general_media_asset
        self.asset.processing_status = GeneralMediaAsset.ProcessingStatus.CLEAN
        self.asset.save(update_fields=("processing_status",))
        with self.assertRaises(PermissionDenied):
            open_released_general_media_asset(self.asset.pk, actor=self.owner, client=self.client_s3)
        self.client_s3.head_object.assert_not_called()

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-media-test",
        ETG_MEDIA_STORAGE_REGION="af-south-1",
        ETG_MEDIA_STORAGE_ENDPOINT_URL="",
        ETG_MEDIA_STORAGE_ACCESS_KEY_ID="",
        ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY="",
    )
    def test_object_checksum_or_size_mismatch_fails_closed(self):
        from .general_media_retrieval import GeneralMediaRetrievalError, open_released_general_media_asset
        self.client_s3.head_object.return_value["Metadata"]["sha256"] = "c" * 64
        with self.assertRaises(GeneralMediaRetrievalError):
            open_released_general_media_asset(self.asset.pk, actor=self.owner, client=self.client_s3)
        self.client_s3.get_object.assert_not_called()
        self.assertEqual(self.asset.access_events.count(), 0)

    def test_access_events_are_append_only(self):
        from django.core.exceptions import ValidationError
        from .models import GeneralMediaAccessEvent
        event = GeneralMediaAccessEvent.objects.create(
            asset=self.asset, accessed_by=self.owner,
        )
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()


class GeneralMediaRetrievalViewTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from .models import GeneralMediaAsset
        User = get_user_model()
        self.owner = User.objects.create_user(
            username="media-stream-owner", email="media-stream-owner@example.test",
            password="Strong-test-password-123",
        )
        self.other = User.objects.create_user(
            username="media-stream-other", email="media-stream-other@example.test",
            password="Strong-test-password-123",
        )
        now = timezone.now()
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.PRODUCT_IMAGE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/stream-private-key",
            sha256_checksum="d" * 64,
            content_type="image/jpeg",
            file_size_bytes=4,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
            scanned_at=now, moderation_reviewed_at=now, released_at=now,
            owner=self.owner,
        )

    def test_other_customer_gets_denied_and_no_private_stream(self):
        self.client.force_login(self.other)
        response = self.client.get(reverse("integrations:retrieve_general_media", args=[self.asset.pk]))
        self.assertEqual(response.status_code, 403)

    def test_ordinary_staff_cannot_retrieve_other_users_media(self):
        ordinary = get_user_model().objects.create_user(
            username="media-stream-ordinary-staff",
            email="media-stream-ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(ordinary)
        response = self.client.get(
            reverse("integrations:retrieve_general_media", args=[self.asset.pk])
        )
        self.assertEqual(response.status_code, 403)

    @patch("integrations.general_media_retrieval.open_released_general_media_asset")
    def test_owner_gets_no_store_attachment_stream(self, retrieve):
        body = Mock()
        body.iter_chunks.return_value = [b"DATA"]
        retrieve.return_value = (self.asset, body)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("integrations:retrieve_general_media", args=[self.asset.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store, max-age=0")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), b"DATA")
        body.close.assert_called_once()

class GeneralMediaPublicAccessAuditTests(TestCase):
    def setUp(self):
        from .models import GeneralMediaAsset

        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/public-audit-test",
            sha256_checksum="f" * 64,
            content_type="image/png",
            file_size_bytes=12,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
        )

    def test_anonymous_delivery_event_is_append_only_and_content_minimised(self):
        from django.core.exceptions import ValidationError
        from .models import GeneralMediaPublicAccessEvent

        event = GeneralMediaPublicAccessEvent.objects.create(
            asset=self.asset,
            creative_type="banner",
            creative_id=42,
            slot="image",
        )
        self.assertIsNotNone(event.delivered_at)
        self.assertFalse({"ip_address", "user_agent", "accessed_by"}.intersection(event.__dict__))
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()



class GeneralMediaOperationsHealthSummaryTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from .models import GeneralMediaAsset, GeneralMediaPublicAccessEvent

        self.staff = get_user_model().objects.create_user(
            username="media-health-staff", email="media-health-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        media_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:media:supervisor",
        )
        self.staff.groups.add(media_group)
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.AD_BANNER,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/health-summary",
            sha256_checksum="a" * 64,
            content_type="image/png",
            file_size_bytes=256,
            processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED,
            moderation_status=GeneralMediaAsset.ModerationStatus.APPROVED,
        )
        GeneralMediaPublicAccessEvent.objects.create(
            asset=self.asset, creative_type="banner", creative_id=7, slot="image",
        )

    def test_staff_dashboard_shows_aggregate_workflow_counts(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("general_media_moderation_center"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status_counts"]["total"], 1)
        self.assertEqual(response.context["status_counts"]["released"], 1)
        self.assertEqual(response.context["recent_public_deliveries"], 1)
        self.assertContains(response, "Public delivery events · 24h")
        self.assertContains(response, "Audit events only; public delivery is disabled")
        self.assertContains(response, "ELEVATE TECHNOLOGIES GROUP")
        self.assertNotContains(response, "ENOCK TECHNOLOGIES GROUP")
        self.assertContains(response, "Private media storage")
        self.assertContains(response, "Disabled")
        self.assertContains(response, "does not contact the storage provider")
        self.assertNotContains(response, "media-quarantine/health-summary")


class ETGWorkerHeartbeatServiceTests(TestCase):
    def test_heartbeat_creates_and_refreshes_same_worker_instance(self):
        from django.utils import timezone
        from .models import ETGWorkerHeartbeat
        from .worker_heartbeat import record_worker_heartbeat

        started = timezone.now()
        first = record_worker_heartbeat(
            worker_name="general-media-scan", instance_id="instance-test-1",
            started_at=started,
        )
        second = record_worker_heartbeat(
            worker_name="general-media-scan", instance_id="instance-test-1",
            started_at=started,
        )
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(
            ETGWorkerHeartbeat.objects.filter(
                worker_name="general-media-scan", instance_id="instance-test-1",
            ).count(),
            1,
        )
        self.assertEqual(second.status, ETGWorkerHeartbeat.Status.RUNNING)

    def test_heartbeat_rejects_unsupported_status(self):
        from django.utils import timezone
        from .worker_heartbeat import record_worker_heartbeat

        with self.assertRaises(ValueError):
            record_worker_heartbeat(
                worker_name="general-media-scan", instance_id="instance-test-2",
                started_at=timezone.now(), status="healthy-ish",
            )


class ETGOperationalIncidentServiceTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.staff = get_user_model().objects.create_user(
            username="incident-staff", email="incident-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.supervisor = get_user_model().objects.create_user(
            username="incident-supervisor", email="incident-supervisor@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        staff_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:infrastructure:staff")
        supervisor_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:infrastructure:supervisor")
        self.staff.groups.add(staff_group)
        self.supervisor.groups.add(supervisor_group)

    def test_incident_lifecycle_is_audited_and_can_be_reopened(self):
        from .models import ETGOperationalIncident, ETGOperationalIncidentEvent
        from .operational_incidents import (
            create_operational_incident, acknowledge_operational_incident,
            assign_operational_incident, resolve_operational_incident,
            reopen_operational_incident,
        )
        incident = create_operational_incident(
            actor=self.staff, title="Scanner unavailable",
            summary="The media scanner stopped responding.",
            source="general-media-scan", severity="high",
        )
        self.assertEqual(incident.status, ETGOperationalIncident.Status.OPEN)
        assign_operational_incident(
            incident_id=incident.pk, actor=self.supervisor, assignee=self.staff,
        )
        incident.refresh_from_db()
        self.assertEqual(incident.assigned_to_id, self.staff.pk)
        acknowledge_operational_incident(
            incident_id=incident.pk, actor=self.staff, note="Investigating service logs.",
        )
        resolve_operational_incident(
            incident_id=incident.pk, actor=self.supervisor,
            note="Scanner service restored and health check passed.",
        )
        reopen_operational_incident(
            incident_id=incident.pk, actor=self.supervisor,
            note="The scanner failed again during follow-up checks.",
        )
        incident.refresh_from_db()
        self.assertEqual(incident.status, ETGOperationalIncident.Status.OPEN)
        self.assertEqual(
            list(incident.events.order_by("pk").values_list("action", flat=True)),
            ["created", "assigned", "acknowledged", "resolved", "reopened"],
        )
        self.assertEqual(ETGOperationalIncidentEvent.objects.filter(incident=incident).count(), 5)

    def test_staff_cannot_resolve_without_supervisor_role(self):
        from django.core.exceptions import PermissionDenied
        from .operational_incidents import create_operational_incident, resolve_operational_incident
        incident = create_operational_incident(
            actor=self.staff, title="Database latency",
            summary="Application database responses are delayed.",
            source="database", severity="medium",
        )
        with self.assertRaises(PermissionDenied):
            resolve_operational_incident(
                incident_id=incident.pk, actor=self.staff,
                note="Attempted resolution without supervisor rights.",
            )

    def test_incident_event_records_are_append_only(self):
        from django.core.exceptions import ValidationError
        from .models import ETGOperationalIncidentEvent
        from .operational_incidents import create_operational_incident
        incident = create_operational_incident(
            actor=self.staff, title="Queue delay",
            summary="A queue is taking longer than expected.",
            source="queue", severity="low",
        )
        event = ETGOperationalIncidentEvent.objects.get(incident=incident)
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()


class ETGOperationalIncidentCentreViewTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.staff = get_user_model().objects.create_user(
            username="incident-centre-staff", email="incident-centre-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name="ETG:DIVISION:infrastructure:staff")
        self.staff.groups.add(group)
        self.supervisor = get_user_model().objects.create_user(
            username="incident-centre-supervisor",
            email="incident-centre-supervisor@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        supervisor_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:supervisor"
        )
        self.supervisor.groups.add(supervisor_group)

    def test_infrastructure_staff_can_record_incident_from_centre(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            "/integrations/business-os/operational-incidents/",
            {
                "action": "create", "title": "Storage provider unavailable",
                "summary": "Private storage health check did not pass.",
                "source": "media-storage", "severity": "high",
            },
        )
        self.assertEqual(response.status_code, 302)
        from .models import ETGOperationalIncident
        self.assertTrue(ETGOperationalIncident.objects.filter(
            title="Storage provider unavailable", created_by=self.staff,
        ).exists())

    def test_unscoped_staff_cannot_view_incident_centre(self):
        unscoped = get_user_model().objects.create_user(
            username="incident-centre-unscoped",
            email="incident-centre-unscoped@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(unscoped)
        response = self.client.get("/integrations/business-os/operational-incidents/")
        self.assertEqual(response.status_code, 403)


    def test_incident_csv_export_is_role_protected_bounded_and_formula_safe(self):
        import csv
        from io import StringIO
        from .operational_incidents import create_operational_incident

        create_operational_incident(
            actor=self.staff, title="=HYPERLINK(\"https://example.test\")",
            summary="Internal detail must not be exported.",
            source="+external-feed", severity="high",
        )
        self.client.force_login(self.staff)
        response = self.client.get(
            "/integrations/business-os/operational-incidents/export/?severity=high"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertEqual(response["X-Export-Max-Rows"], "5000")
        rows = list(csv.reader(StringIO(response.content.decode("utf-8"))))
        self.assertEqual(rows[0][0], "Title")
        self.assertEqual(rows[1][0], '\'=HYPERLINK("https://example.test")')
        self.assertEqual(rows[1][1], "'+external-feed")
        self.assertNotIn("Internal detail", response.content.decode("utf-8"))

        unscoped = get_user_model().objects.create_user(
            username="incident-export-unscoped", password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(unscoped)
        denied = self.client.get("/integrations/business-os/operational-incidents/export/")
        self.assertEqual(denied.status_code, 403)

    def test_incident_centre_filters_by_status_and_severity(self):
        from .operational_incidents import create_operational_incident
        create_operational_incident(
            actor=self.staff, title="Critical scanner failure",
            summary="The scanner is not responding.",
            source="media-scanner", severity="critical",
        )
        create_operational_incident(
            actor=self.staff, title="Low queue delay",
            summary="A non-urgent queue delay was detected.",
            source="queue", severity="low",
        )
        self.client.force_login(self.staff)
        response = self.client.get(
            "/integrations/business-os/operational-incidents/?status=open&severity=critical"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Critical scanner failure")
        self.assertNotContains(response, "Low queue delay")
        self.assertEqual(response.context["incident_counts"]["open"], 2)


    def test_incident_reporting_metrics_include_age_durations_and_worker_snapshot(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import ETGOperationalIncident, ETGWorkerHeartbeat
        from .operational_incidents import create_operational_incident

        now = timezone.now()
        old_open = create_operational_incident(
            actor=self.staff, title="Old critical incident",
            summary="An unresolved critical service issue remains open.",
            source="database", severity="critical",
        )
        ETGOperationalIncident.objects.filter(pk=old_open.pk).update(
            created_at=now - timedelta(hours=26),
        )

        acknowledged = create_operational_incident(
            actor=self.staff, title="Acknowledged incident",
            summary="An issue is being investigated by the team.",
            source="queue", severity="medium",
        )
        ETGOperationalIncident.objects.filter(pk=acknowledged.pk).update(
            created_at=now - timedelta(hours=1),
            acknowledged_at=now - timedelta(minutes=45),
            status=ETGOperationalIncident.Status.ACKNOWLEDGED,
        )

        resolved = create_operational_incident(
            actor=self.staff, title="Resolved incident",
            summary="A previously reported service issue was fixed.",
            source="storage", severity="low",
        )
        ETGOperationalIncident.objects.filter(pk=resolved.pk).update(
            created_at=now - timedelta(hours=2),
            resolved_at=now - timedelta(hours=1, minutes=20),
            status=ETGOperationalIncident.Status.RESOLVED,
        )

        ETGWorkerHeartbeat.objects.create(
            worker_name="general-media-scan", instance_id="private-test-instance",
            status=ETGWorkerHeartbeat.Status.RUNNING,
            started_at=now - timedelta(minutes=5), last_seen_at=now,
        )
        self.client.force_login(self.staff)
        response = self.client.get("/integrations/business-os/operational-incidents/")

        self.assertEqual(response.status_code, 200)
        metrics = response.context["incident_metrics"]
        self.assertEqual(metrics["created_30d"], 3)
        self.assertEqual(metrics["open_over_24h"], 1)
        self.assertEqual(metrics["high_priority_open"], 1)
        self.assertEqual(metrics["average_ack_minutes"], 15.0)
        self.assertEqual(metrics["average_resolution_minutes"], 40.0)
        self.assertEqual(response.context["worker_health"]["tracked"], 1)
        self.assertEqual(response.context["worker_health"]["running"], 1)
        self.assertNotContains(response, "private-test-instance")

    def test_incident_creation_notifies_only_infrastructure_supervisors(self):
        from notifications.models import Notification
        from .operational_incidents import create_operational_incident
        with self.captureOnCommitCallbacks(execute=True):
            incident = create_operational_incident(
                actor=self.staff, title="Private storage unavailable",
                summary="The private media storage check failed.",
                source="media-storage", severity="high",
            )
        self.assertTrue(Notification.objects.filter(
            user=self.supervisor, related_type="operational_incident",
            related_id=incident.pk,
        ).exists())
        self.assertFalse(Notification.objects.filter(
            user=self.staff, related_type="operational_incident",
            related_id=incident.pk,
        ).exists())

    def test_incident_assignment_notifies_assignee(self):
        from notifications.models import Notification
        from .operational_incidents import create_operational_incident, assign_operational_incident
        with self.captureOnCommitCallbacks(execute=True):
            incident = create_operational_incident(
                actor=self.staff, title="Delayed media scan",
                summary="The scanner queue is delayed.",
                source="media-scan", severity="medium",
            )
            assign_operational_incident(
                incident_id=incident.pk, actor=self.supervisor, assignee=self.staff,
            )
        self.assertTrue(Notification.objects.filter(
            user=self.staff, related_type="operational_incident",
            related_id=incident.pk, title="ETG incident assigned to you",
        ).exists())


class WorkerAlertIncidentSyncTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.supervisor = get_user_model().objects.create_user(
            username="worker-alert-supervisor",
            email="worker-alert-supervisor@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:infrastructure:supervisor"
        )
        self.supervisor.groups.add(group)

    def test_error_heartbeat_creates_one_incident_across_repeated_syncs(self):
        from django.utils import timezone
        from .models import ETGOperationalIncident, ETGWorkerHeartbeat
        from .worker_heartbeat import record_worker_heartbeat
        from .management.commands.sync_worker_alert_incidents import sync_worker_alert_incidents
        record_worker_heartbeat(
            worker_name="general-media-scan",
            instance_id="test-worker-instance",
            started_at=timezone.now(),
            status=ETGWorkerHeartbeat.Status.ERROR,
        )
        first = sync_worker_alert_incidents()
        second = sync_worker_alert_incidents()
        self.assertEqual(first["created"], 1)
        self.assertEqual(second["created"], 0)
        self.assertEqual(
            ETGOperationalIncident.objects.filter(source_key__isnull=False).count(), 1,
        )
        self.assertEqual(
            ETGOperationalIncident.objects.get(source_key__isnull=False).source,
            "worker-heartbeat",
        )

    def test_sync_does_not_invent_incidents_when_no_supervisor_exists(self):
        from django.contrib.auth.models import Group
        from django.utils import timezone
        from .models import ETGOperationalIncident, ETGWorkerHeartbeat
        from .worker_heartbeat import record_worker_heartbeat
        from .management.commands.sync_worker_alert_incidents import sync_worker_alert_incidents
        self.supervisor.groups.clear()
        record_worker_heartbeat(
            worker_name="trade-evidence-scan",
            instance_id="test-worker-instance-2",
            started_at=timezone.now(),
            status=ETGWorkerHeartbeat.Status.ERROR,
        )
        result = sync_worker_alert_incidents()
        self.assertEqual(result["created"], 0)
        self.assertEqual(result["reason"], "no_active_infrastructure_supervisor")
        self.assertEqual(ETGOperationalIncident.objects.count(), 0)

    def test_stale_running_heartbeat_creates_one_medium_incident(self):
        from datetime import timedelta
        from django.test import override_settings
        from django.utils import timezone
        from .models import ETGOperationalIncident, ETGWorkerHeartbeat
        from .worker_heartbeat import record_worker_heartbeat
        from .management.commands.sync_worker_alert_incidents import sync_worker_alert_incidents
        heartbeat = record_worker_heartbeat(
            worker_name="trade-evidence-scan",
            instance_id="stale-worker-instance",
            started_at=timezone.now(),
            status=ETGWorkerHeartbeat.Status.RUNNING,
        )
        ETGWorkerHeartbeat.objects.filter(pk=heartbeat.pk).update(
            last_seen_at=timezone.now() - timedelta(minutes=10)
        )
        with override_settings(ETG_WORKER_HEARTBEAT_STALE_SECONDS=180):
            result = sync_worker_alert_incidents()
        incident = ETGOperationalIncident.objects.get(source_key__isnull=False)
        self.assertEqual(result["created"], 1)
        self.assertEqual(incident.severity, ETGOperationalIncident.Severity.MEDIUM)
        self.assertIn("heartbeat stale", incident.title)

    def test_dry_run_reports_candidates_without_creating_incidents(self):
        from django.utils import timezone
        from .models import ETGOperationalIncident, ETGWorkerHeartbeat
        from .worker_heartbeat import record_worker_heartbeat
        from .management.commands.sync_worker_alert_incidents import sync_worker_alert_incidents
        record_worker_heartbeat(
            worker_name="general-media-scan",
            instance_id="dry-run-worker-instance",
            started_at=timezone.now(),
            status=ETGWorkerHeartbeat.Status.ERROR,
        )
        result = sync_worker_alert_incidents(dry_run=True)
        self.assertEqual(result["created"], 1)
        self.assertEqual(ETGOperationalIncident.objects.count(), 0)
