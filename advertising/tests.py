from datetime import timedelta
import io
from types import SimpleNamespace
from unittest.mock import patch
from decimal import Decimal

from django.contrib.admin import AdminSite
from django.contrib.admin.models import LogEntry
from django.test import RequestFactory
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient
from django.utils import timezone

from users.models import User
from .admin import AdCampaignAdmin
from .models import AdCampaign, AdCampaignInvoice, AdBillingEvent, Banner, ProductPromotion, VideoAd, Sponsorship
from .services import issue_campaign_invoice, verify_campaign_payment, activate_paid_campaign
from .forms import AdvertiserBannerForm, AdvertiserProductPromotionForm, AdvertiserVideoAdForm
from catalog.models import Category, Product
from sellers.models import SellerProfile
from .services import pause_campaign, review_campaign, submit_campaign


def grant_advertising_supervisor(user):
    from django.contrib.auth.models import Group
    group, _ = Group.objects.get_or_create(name="ETG:DIVISION:advertising:supervisor")
    user.groups.add(group)


def grant_finance_supervisor(user):
    from django.contrib.auth.models import Group
    group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")
    user.groups.add(group)


class CampaignModerationServiceTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="advertiser", email="advertiser@example.com",
            password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="ad-reviewer", email="reviewer@example.com",
            password="Strong-password-123", is_staff=True,
        )
        grant_advertising_supervisor(self.staff)
        self.campaign = AdCampaign.objects.create(
            name="Uganda launch", advertiser=self.advertiser,
            budget=Decimal("100000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=8),
        )
        Banner.objects.create(
            campaign=self.campaign, title="Launch banner",
            image="ads/test-banner.png", link_url="https://example.com",
            placement="header",
        )

    def test_advertiser_submits_campaign_for_review(self):
        result = submit_campaign(self.campaign, self.advertiser)
        self.assertEqual(result.status, "pending_review")

    def test_other_advertiser_cannot_submit_campaign(self):
        other = User.objects.create_user(username="other", password="Strong-password-123")
        with self.assertRaises(PermissionDenied):
            submit_campaign(self.campaign, other)

    def test_campaign_without_creative_cannot_enter_review(self):
        empty_campaign = AdCampaign.objects.create(
            name="No creative", advertiser=self.advertiser,
            budget=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        with self.assertRaises(ValidationError):
            submit_campaign(empty_campaign, self.advertiser)
        empty_campaign.refresh_from_db()
        self.assertEqual(empty_campaign.status, "draft")

    def test_staff_approval_does_not_activate_campaign(self):
        submit_campaign(self.campaign, self.advertiser)
        result = review_campaign(self.campaign, self.staff, "approved")
        self.assertEqual(result.status, "approved")
        self.assertNotEqual(result.status, "active")
        self.assertEqual(LogEntry.objects.filter(object_id=str(result.pk)).count(), 1)

    def test_rejection_requires_reason_and_is_audited(self):
        submit_campaign(self.campaign, self.advertiser)
        with self.assertRaises(ValidationError):
            review_campaign(self.campaign, self.staff, "rejected")
        result = review_campaign(
            self.campaign, self.staff, "rejected",
            "Creative needs clearer disclosures.",
        )
        self.assertEqual(result.status, "rejected")
        entry = LogEntry.objects.get(object_id=str(result.pk))
        self.assertIn("Creative needs clearer disclosures.", entry.change_message)

    def test_non_staff_cannot_review(self):
        submit_campaign(self.campaign, self.advertiser)
        with self.assertRaises(PermissionDenied):
            review_campaign(self.campaign, self.advertiser, "approved")

    def test_ordinary_staff_without_advertising_role_cannot_review(self):
        ordinary = User.objects.create_user(
            username="unscoped-ad-staff", password="Strong-password-123", is_staff=True,
        )
        submit_campaign(self.campaign, self.advertiser)
        with self.assertRaises(PermissionDenied):
            review_campaign(self.campaign, ordinary, "approved")

    def test_campaign_cannot_be_reviewed_twice(self):
        submit_campaign(self.campaign, self.advertiser)
        review_campaign(self.campaign, self.staff, "approved")
        with self.assertRaises(ValidationError):
            review_campaign(self.campaign, self.staff, "rejected", "Changed decision")

    def test_campaign_cannot_be_paused_before_activation(self):
        with self.assertRaises(ValidationError):
            pause_campaign(self.campaign, self.advertiser)

    def test_only_owner_or_staff_can_pause_active_campaign(self):
        self.campaign.status = "active"
        self.campaign.save(update_fields=["status"])
        other = User.objects.create_user(username="unrelated", password="Strong-password-123")
        with self.assertRaises(PermissionDenied):
            pause_campaign(self.campaign, other)

    def test_owner_can_pause_active_campaign_and_action_is_audited(self):
        self.campaign.status = "active"
        self.campaign.save(update_fields=["status"])
        result = pause_campaign(self.campaign, self.advertiser)
        self.assertEqual(result.status, "paused")
        self.assertTrue(LogEntry.objects.filter(
            object_id=str(result.pk),
            change_message__contains="paused",
        ).exists())

    def test_expired_campaign_cannot_be_submitted(self):
        self.campaign.end_date = timezone.now() - timedelta(days=1)
        self.campaign.save(update_fields=["end_date"])
        with self.assertRaises(ValidationError):
            submit_campaign(self.campaign, self.advertiser)



class CampaignModerationApiTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="api-advertiser", email="api-advertiser@example.com", password="Strong-password-123",
        )
        self.other = User.objects.create_user(
            username="api-other", email="api-other@example.com", password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="api-reviewer", email="api-reviewer@example.com", password="Strong-password-123", is_staff=True,
        )
        grant_advertising_supervisor(self.staff)
        self.campaign = AdCampaign.objects.create(
            name="API campaign", advertiser=self.advertiser,
            budget=Decimal("50000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
        )
        Banner.objects.create(
            campaign=self.campaign, title="API launch banner",
            image="ads/api-banner.png", link_url="https://example.com",
            placement="header",
        )
        self.client = APIClient()
        self.submit_url = reverse(
            "advertising-campaign-submit-for-review", args=[self.campaign.pk],
        )
        self.review_url = reverse(
            "advertising-campaign-review", args=[self.campaign.pk],
        )

    def test_owner_can_submit_campaign_through_api(self):
        self.client.force_authenticate(self.advertiser)
        response = self.client.post(self.submit_url, {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, "pending_review")

    def test_other_advertiser_cannot_access_campaign_review_endpoint(self):
        self.client.force_authenticate(self.other)
        response = self.client.post(self.submit_url, {}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_ordinary_staff_cannot_review_campaign(self):
        submit_campaign(self.campaign, self.advertiser)
        ordinary = User.objects.create_user(
            username="api-unscoped-staff", password="Strong-password-123", is_staff=True,
        )
        self.client.force_authenticate(ordinary)
        response = self.client.post(self.review_url, {"decision": "approved"}, format="json")
        self.assertEqual(response.status_code, 404)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, "pending_review")

    def test_staff_can_approve_but_campaign_remains_inactive(self):
        submit_campaign(self.campaign, self.advertiser)
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            self.review_url, {"decision": "approved"}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, "approved")
        self.assertNotEqual(self.campaign.status, "active")

    def test_non_staff_cannot_review_campaign(self):
        submit_campaign(self.campaign, self.advertiser)
        self.client.force_authenticate(self.advertiser)
        response = self.client.post(
            self.review_url, {"decision": "approved"}, format="json",
        )
        self.assertEqual(response.status_code, 403)



class CampaignAdminModerationLockTests(TestCase):
    def test_reviewed_campaign_fields_are_read_only_in_admin(self):
        user = User.objects.create_user(
            username="admin-review", password="Strong-password-123", is_staff=True,
        )
        campaign = AdCampaign.objects.create(
            name="Locked campaign", advertiser=user, budget=Decimal("1000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=3), status="approved",
        )
        request = RequestFactory().get("/admin/advertising/adcampaign/")
        request.user = user
        readonly = AdCampaignAdmin(AdCampaign, AdminSite()).get_readonly_fields(
            request, campaign,
        )
        self.assertIn("name", readonly)
        self.assertIn("budget", readonly)
        self.assertIn("status", readonly)



class StaffCampaignModerationPageTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="page-advertiser", email="owner@example.com",
            password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="page-reviewer", password="Strong-password-123", is_staff=True,
        )
        grant_advertising_supervisor(self.staff)
        self.campaign = AdCampaign.objects.create(
            name="Moderation page campaign", advertiser=self.advertiser,
            budget=Decimal("20000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
            status="pending_review",
        )
        self.url = reverse("advertising_staff_moderation")

    def test_customer_cannot_open_staff_moderation_page(self):
        self.client.force_login(self.advertiser)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_ordinary_staff_cannot_open_moderation_queue(self):
        ordinary = User.objects.create_user(
            username="page-unscoped-staff", email="page-unscoped-staff@example.test",
            password="Strong-password-123", is_staff=True,
        )
        self.client.force_login(ordinary)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_staff_can_open_moderation_queue(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Moderation page campaign")
        self.assertContains(response, "Approve")

    def test_staff_approval_uses_review_service_and_does_not_activate(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {
            "campaign_id": self.campaign.pk,
            "decision": "approved",
        })
        self.assertRedirects(response, self.url)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, "approved")
        self.assertNotEqual(self.campaign.status, "active")



class CampaignBillingServiceTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="billing-owner", email="billing-owner@example.com",
            password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="billing-finance", email="billing-finance@example.com",
            password="Strong-password-123", is_staff=True,
        )
        grant_finance_supervisor(self.staff)
        now = timezone.now()
        self.campaign = AdCampaign.objects.create(
            name="Paid launch", advertiser=self.advertiser,
            budget=Decimal("75000"), status="approved",
            start_date=now - timedelta(hours=1),
            end_date=now + timedelta(days=4),
        )

    def test_owner_can_issue_one_invoice_only(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        again = issue_campaign_invoice(self.campaign, self.advertiser)
        self.assertEqual(invoice.pk, again.pk)
        self.assertEqual(invoice.amount, Decimal("75000"))
        self.assertEqual(invoice.currency, "UGX")
        self.assertEqual(invoice.status, "pending")
        self.assertEqual(AdBillingEvent.objects.filter(invoice=invoice).count(), 1)

    def test_other_user_cannot_issue_invoice(self):
        other = User.objects.create_user(
            username="billing-other", email="billing-other@example.com",
            password="Strong-password-123",
        )
        with self.assertRaises(PermissionDenied):
            issue_campaign_invoice(self.campaign, other)

    def test_only_staff_can_verify_payment(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        with self.assertRaises(PermissionDenied):
            verify_campaign_payment(invoice, self.advertiser, "mobile_money", "MM-12345")

    def test_ordinary_staff_without_finance_role_cannot_verify_or_activate(self):
        ordinary = User.objects.create_user(
            username="unscoped-finance-staff", password="Strong-password-123", is_staff=True,
        )
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        with self.assertRaises(PermissionDenied):
            verify_campaign_payment(invoice, ordinary, "mobile_money", "UNAUTHORISED-REF")
        with self.assertRaises(PermissionDenied):
            activate_paid_campaign(self.campaign, ordinary)

    def test_invoice_cannot_be_marked_paid_without_staff_verification(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        with self.assertRaises(ValidationError):
            activate_paid_campaign(self.campaign, self.staff)

    def test_staff_verification_and_activation_require_creative(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        paid = verify_campaign_payment(
            invoice, self.staff, "mobile_money", "MM-ETG-98765",
        )
        self.assertEqual(paid.status, "paid")
        with self.assertRaises(ValidationError):
            activate_paid_campaign(self.campaign, self.staff)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, "approved")

    def test_verified_payment_activates_campaign_and_creative(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        verify_campaign_payment(
            invoice, self.staff, "bank_transfer", "BANK-ETG-12345",
        )
        banner = Banner.objects.create(
            campaign=self.campaign, title="Launch banner",
            image="ads/banners/launch.png",
            link_url="https://example.com",
            placement="header",
        )
        active = activate_paid_campaign(self.campaign, self.staff)
        banner.refresh_from_db()
        self.assertEqual(active.status, "active")
        self.assertTrue(banner.active)
        self.assertTrue(AdBillingEvent.objects.filter(
            invoice=invoice, event_type="campaign_activated",
        ).exists())

    def test_campaign_with_quarantined_creative_cannot_be_activated(self):
        from integrations.models import GeneralMediaAsset

        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        verify_campaign_payment(
            invoice, self.staff, "mobile_money", "MEDIA-GATE-RECEIPT-1",
        )
        asset = GeneralMediaAsset.objects.create(
            asset_type="ad_banner", storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/campaign-activation-gate",
            sha256_checksum="c" * 64, content_type="image/png",
            file_size_bytes=256, processing_status="queued",
            owner=self.advertiser, created_by=self.advertiser,
        )
        banner = Banner.objects.create(
            campaign=self.campaign, title="Quarantined creative",
            image="ads/legacy-fallback.png", media_asset=asset,
            link_url="https://example.com", placement="header",
        )
        with self.assertRaises(ValidationError):
            activate_paid_campaign(self.campaign, self.staff)
        self.campaign.refresh_from_db()
        banner.refresh_from_db()
        self.assertEqual(self.campaign.status, "approved")
        self.assertFalse(banner.active)

    def test_payment_reference_cannot_be_reused(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        verify_campaign_payment(invoice, self.staff, "mobile_money", "RECEIPT-UNIQUE-1")
        second = AdCampaign.objects.create(
            name="Second paid launch", advertiser=self.advertiser,
            budget=Decimal("25000"), status="approved",
            start_date=timezone.now() - timedelta(hours=1),
            end_date=timezone.now() + timedelta(days=3),
        )
        second_invoice = issue_campaign_invoice(second, self.advertiser)
        with self.assertRaises(ValidationError):
            verify_campaign_payment(
                second_invoice, self.staff, "mobile_money", "RECEIPT-UNIQUE-1",
            )

    def test_billing_events_are_immutable(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        event = AdBillingEvent.objects.get(invoice=invoice)
        event.note = "tampered"
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()


class CampaignBillingApiTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="invoice-owner", email="invoice-owner@example.com",
            password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="invoice-staff", email="invoice-staff@example.com",
            password="Strong-password-123", is_staff=True,
        )
        grant_finance_supervisor(self.staff)
        self.campaign = AdCampaign.objects.create(
            name="Invoice API", advertiser=self.advertiser,
            budget=Decimal("30000"), status="approved",
            start_date=timezone.now() - timedelta(hours=1),
            end_date=timezone.now() + timedelta(days=3),
        )
        self.client = APIClient()
        self.invoice_url = reverse("advertising-campaign-invoice", args=[self.campaign.pk])
        self.activate_url = reverse("advertising-campaign-activate", args=[self.campaign.pk])

    def test_advertiser_can_request_invoice_but_cannot_verify_or_activate(self):
        self.client.force_authenticate(self.advertiser)
        issued = self.client.post(self.invoice_url, {}, format="json")
        self.assertEqual(issued.status_code, 200)
        invoice = AdCampaignInvoice.objects.get(campaign=self.campaign)
        verify_url = reverse("advertising-campaign-verify-payment", args=[self.campaign.pk])
        verify = self.client.post(
            verify_url,
            {"payment_method": "mobile_money", "payment_reference": "NOT-A-RECEIPT"},
            format="json",
        )
        activate = self.client.post(self.activate_url, {}, format="json")
        self.assertEqual(verify.status_code, 403)
        self.assertEqual(activate.status_code, 403)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "pending")

    def test_advertiser_submits_payment_reference_without_marking_invoice_paid(self):
        self.client.force_authenticate(self.advertiser)
        invoice_request = self.client.post(self.invoice_url, {}, format="json")
        self.assertEqual(invoice_request.status_code, 200)
        submit_url = reverse("advertising-campaign-submit-payment-reference", args=[self.campaign.pk])
        response = self.client.post(submit_url, {
            "payment_method": "mobile_money",
            "payment_reference": "UG-MOMO-CLAIM-12345",
        }, format="json")
        self.assertEqual(response.status_code, 202)
        invoice = AdCampaignInvoice.objects.get(campaign=self.campaign)
        self.assertEqual(invoice.status, "pending")
        event = AdBillingEvent.objects.get(invoice=invoice, event_type="payment_reference_submitted")
        self.assertIn("UG-MOMO-CLAIM-12345", event.note)

    def test_duplicate_advertiser_payment_reference_is_rejected(self):
        self.client.force_authenticate(self.advertiser)
        self.client.post(self.invoice_url, {}, format="json")
        submit_url = reverse("advertising-campaign-submit-payment-reference", args=[self.campaign.pk])
        payload = {"payment_method": "bank_transfer", "payment_reference": "DUPLICATE-CLAIM-1"}
        self.assertEqual(self.client.post(submit_url, payload, format="json").status_code, 202)
        self.assertEqual(self.client.post(submit_url, payload, format="json").status_code, 400)

    def test_staff_cannot_activate_before_verified_payment(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(self.activate_url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, "approved")



class StaffCampaignBillingPageTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="billing-page-owner", email="billing-page-owner@example.com",
            password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="billing-page-staff", email="billing-page-staff@example.com",
            password="Strong-password-123", is_staff=True,
        )
        grant_finance_supervisor(self.staff)
        self.campaign = AdCampaign.objects.create(
            name="Finance queue campaign", advertiser=self.advertiser,
            budget=Decimal("45000"), status="approved",
            start_date=timezone.now() - timedelta(hours=1),
            end_date=timezone.now() + timedelta(days=2),
        )
        self.invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        self.url = reverse("advertising_staff_billing")
        self.api_client = APIClient()
        self.activate_url = reverse(
            "advertising-campaign-activate", args=[self.campaign.pk],
        )

    def test_customer_cannot_open_finance_queue(self):
        self.client.force_login(self.advertiser)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_ordinary_staff_cannot_open_finance_queue(self):
        ordinary = User.objects.create_user(
            username="billing-page-unscoped-staff",
            password="Strong-password-123", is_staff=True,
        )
        self.client.force_login(ordinary)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_staff_can_verify_payment_from_finance_queue(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {
            "invoice_id": self.invoice.pk,
            "billing_action": "verify",
            "payment_method": "mobile_money",
            "payment_reference": "FINANCE-PAGE-REF-001",
        })
        self.assertRedirects(response, self.url)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "paid")
        self.assertEqual(self.invoice.verified_by, self.staff)


    def test_finance_dashboard_separates_verified_and_pending_totals(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["summary"]["pending_count"], 1)
        self.assertEqual(response.context["summary"]["paid_count"], 0)
        self.assertEqual(response.context["summary"]["pending_totals"][0]["total"], Decimal("45000"))
        self.assertContains(response, "Outstanding invoices by currency")
        self.assertContains(response, "Verified collections by currency")

    def test_finance_dashboard_searches_submitted_payment_references(self):
        self.client.force_login(self.staff)
        AdBillingEvent.objects.create(
            invoice=self.invoice, actor=self.advertiser,
            event_type="payment_reference_submitted",
            note="Advertiser payment reference submitted · method=mobile_money · reference=SEARCHABLE-MOMO-REF",
        )
        response = self.client.get(self.url, {"q": "SEARCHABLE-MOMO-REF"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["invoices"]), [self.invoice])

    def test_staff_can_export_filtered_finance_records_as_csv(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url, {"export": "csv", "status": "pending"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertIn("Finance queue campaign", response.content.decode("utf-8-sig"))
        self.assertIn("45000", response.content.decode("utf-8-sig"))

    def test_finance_dashboard_filters_invoice_status(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url, {"status": "pending"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["invoices"]), [self.invoice])

    def test_staff_verifies_payment_then_activates_campaign_through_api(self):
        invoice = issue_campaign_invoice(self.campaign, self.advertiser)
        Banner.objects.create(
            campaign=self.campaign, title="API launch banner",
            image="ads/banners/api-launch.png",
            link_url="https://example.com", placement="header",
        )
        verify_url = reverse(
            "advertising-campaign-verify-payment", args=[self.campaign.pk],
        )
        self.api_client.force_authenticate(self.staff)
        verified = self.api_client.post(
            verify_url,
            {"payment_method": "bank_transfer", "payment_reference": "API-PAID-REF-991"},
            format="json",
        )
        self.assertEqual(verified.status_code, 200)
        activated = self.api_client.post(self.activate_url, {}, format="json")
        self.assertEqual(activated.status_code, 200)
        self.campaign.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(self.campaign.status, "active")
        self.assertEqual(invoice.status, "paid")



class AdvertiserCampaignCentreTests(TestCase):
    def setUp(self):
        self.advertiser = User.objects.create_user(
            username="self-service-advertiser",
            email="self-service-advertiser@example.com",
            password="Strong-password-123",
        )
        self.other = User.objects.create_user(
            username="another-advertiser",
            email="another-advertiser@example.com",
            password="Strong-password-123",
        )
        self.url = reverse("advertiser_campaign_center")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_advertiser_can_open_campaign_centre(self):
        self.client.force_login(self.advertiser)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create an advertising campaign")
        self.assertContains(response, "Your campaigns")

    def test_invoice_print_view_is_available_only_to_owning_advertiser(self):
        campaign = AdCampaign.objects.create(
            name="Invoice privacy test", advertiser=self.advertiser,
            budget=Decimal("42000"), status="approved",
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
        )
        invoice = issue_campaign_invoice(campaign, self.advertiser)
        url = reverse("advertiser_campaign_invoice", args=[invoice.pk])
        self.client.force_login(self.advertiser)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"ETG-AD-{invoice.pk}")
        self.assertContains(response, "Print / Save as PDF")
        self.assertContains(response, "Payment not yet verified")
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_anonymous_user_cannot_open_invoice_print_view(self):
        campaign = AdCampaign.objects.create(
            name="Private invoice", advertiser=self.advertiser,
            budget=Decimal("12000"), status="approved",
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
        )
        invoice = issue_campaign_invoice(campaign, self.advertiser)
        response = self.client.get(
            reverse("advertiser_campaign_invoice", args=[invoice.pk])
        )
        self.assertEqual(response.status_code, 302)

    def test_advertiser_metrics_are_scoped_to_own_campaigns(self):
        own = AdCampaign.objects.create(
            name="My measured campaign", advertiser=self.advertiser,
            budget=Decimal("25000"), impressions=200, clicks=10,
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        AdCampaign.objects.create(
            name="Other measured campaign", advertiser=self.other,
            budget=Decimal("990000"), impressions=9000, clicks=900,
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        self.client.force_login(self.advertiser)
        response = self.client.get(self.url)
        self.assertEqual(response.context["summary"]["campaign_count"], 1)
        self.assertEqual(response.context["summary"]["impressions"], 200)
        self.assertEqual(response.context["summary"]["clicks"], 10)
        self.assertEqual(response.context["summary"]["ctr"], 5.0)

    def test_advertiser_can_create_owned_draft_campaign(self):
        self.client.force_login(self.advertiser)
        start = (timezone.localtime(timezone.now()) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        end = (timezone.localtime(timezone.now()) + timedelta(days=6)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(self.url, {
            "action": "create",
            "name": "Butaleja business launch",
            "description": "Promote local products and services.",
            "budget": "65000.00",
            "start_date": start,
            "end_date": end,
            "target_country": "Uganda",
        })
        self.assertRedirects(response, self.url)
        campaign = AdCampaign.objects.get(name="Butaleja business launch")
        self.assertEqual(campaign.advertiser, self.advertiser)
        self.assertEqual(campaign.status, "draft")
        self.assertEqual(campaign.budget, Decimal("65000.00"))

    def test_campaign_cannot_be_created_with_zero_budget(self):
        self.client.force_login(self.advertiser)
        start = (timezone.localtime(timezone.now()) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        end = (timezone.localtime(timezone.now()) + timedelta(days=6)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(self.url, {
            "action": "create", "name": "Invalid budget",
            "budget": "0", "start_date": start, "end_date": end,
            "target_country": "Uganda",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(AdCampaign.objects.filter(name="Invalid budget").exists())

    def test_advertiser_cannot_submit_another_users_campaign(self):
        campaign = AdCampaign.objects.create(
            name="Private campaign", advertiser=self.other,
            budget=Decimal("15000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=3),
        )
        self.client.force_login(self.advertiser)
        response = self.client.post(self.url, {
            "action": "submit", "campaign_id": campaign.pk,
        })
        self.assertEqual(response.status_code, 404)
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, "draft")


    def test_owner_can_edit_draft_campaign(self):
        campaign = AdCampaign.objects.create(
            name="Original draft", advertiser=self.advertiser,
            budget=Decimal("12000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        self.client.force_login(self.advertiser)
        edit_page = self.client.get(self.url, {"edit": campaign.pk})
        self.assertEqual(edit_page.status_code, 200)
        self.assertContains(edit_page, "Edit campaign draft")
        start = (timezone.localtime(timezone.now()) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        end = (timezone.localtime(timezone.now()) + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(self.url, {
            "action": "save", "campaign_id": campaign.pk,
            "name": "Updated draft", "description": "Updated campaign description",
            "budget": "18000", "start_date": start, "end_date": end,
            "target_country": "Uganda",
        })
        self.assertRedirects(response, self.url)
        campaign.refresh_from_db()
        self.assertEqual(campaign.name, "Updated draft")
        self.assertEqual(campaign.status, "draft")

    def test_advertiser_cannot_edit_another_users_campaign(self):
        campaign = AdCampaign.objects.create(
            name="Other user's draft", advertiser=self.other,
            budget=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        self.client.force_login(self.advertiser)
        response = self.client.get(self.url, {"edit": campaign.pk})
        self.assertEqual(response.status_code, 404)

    def test_approved_campaign_cannot_be_edited(self):
        campaign = AdCampaign.objects.create(
            name="Approved and locked", advertiser=self.advertiser,
            budget=Decimal("10000"), status="approved",
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        self.client.force_login(self.advertiser)
        response = self.client.get(self.url, {"edit": campaign.pk})
        self.assertEqual(response.status_code, 404)

    def test_product_promotion_form_only_offers_own_verified_active_products(self):
        campaign = AdCampaign.objects.create(
            name="My product promotion", advertiser=self.advertiser,
            budget=Decimal("20000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        category = Category.objects.create(name="Electronics", slug="electronics")
        own_store = SellerProfile.objects.create(
            user=self.advertiser, store_name="Enock Test Store",
            store_slug="enock-test-store", status="verified",
        )
        own_product = Product.objects.create(
            name="Solar lamp", slug="solar-lamp-ad-test",
            category=category, seller=own_store, sku="SOLAR-AD-001",
            price=Decimal("50000"), status="active",
        )
        pending_product = Product.objects.create(
            name="Pending lamp", slug="pending-lamp-ad-test",
            category=category, seller=own_store, sku="SOLAR-AD-002",
            price=Decimal("30000"), status="pending",
        )
        other_user = User.objects.create_user(
            username="product-owner-other", email="product-owner-other@example.com",
            password="Strong-password-123",
        )
        other_store = SellerProfile.objects.create(
            user=other_user, store_name="Other Test Store",
            store_slug="other-test-store", status="verified",
        )
        other_product = Product.objects.create(
            name="Other solar lamp", slug="other-solar-lamp-ad-test",
            category=category, seller=other_store, sku="SOLAR-AD-003",
            price=Decimal("40000"), status="active",
        )
        promotion_form = AdvertiserProductPromotionForm(user=self.advertiser)
        product_choices = list(promotion_form.fields["product"].queryset)
        campaign_choices = list(promotion_form.fields["campaign"].queryset)
        self.assertEqual([product.pk for product in product_choices], [own_product.pk])
        self.assertEqual([item.pk for item in campaign_choices], [campaign.pk])
        self.assertNotIn(pending_product, product_choices)
        self.assertNotIn(other_product, product_choices)
        form = AdvertiserProductPromotionForm(
            data={
                "campaign": campaign.pk, "product": own_product.pk,
                "discount_type": "percentage", "discount_value": "10",
                "promotion_text": "Save on solar lighting",
                "badge_text": "10% OFF",
            },
            user=self.advertiser,
        )
        self.assertTrue(form.is_valid(), form.errors)
        promotion = form.save()
        self.assertFalse(promotion.active)

    def test_video_form_campaigns_are_owner_scoped_and_video_extension_is_checked(self):
        draft = AdCampaign.objects.create(
            name="Video draft", advertiser=self.advertiser,
            budget=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        other_draft = AdCampaign.objects.create(
            name="Other video draft", advertiser=self.other,
            budget=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        choices = list(
            AdvertiserVideoAdForm(user=self.advertiser).fields["campaign"].queryset
        )
        self.assertEqual([item.pk for item in choices], [draft.pk])
        self.assertNotIn(other_draft, choices)
        form = AdvertiserVideoAdForm(user=self.advertiser)
        form.cleaned_data = {
            "video_file": SimpleUploadedFile("malware.exe", b"not a video"),
        }
        with self.assertRaises(ValidationError):
            form.clean_video_file()

    def test_banner_image_rejects_unsupported_extension_and_oversize_files(self):
        unsupported = SimpleUploadedFile("banner.svg", b"<svg></svg>", content_type="image/svg+xml")
        form = AdvertiserBannerForm(user=self.advertiser)
        form.cleaned_data = {"image": unsupported}
        with self.assertRaises(ValidationError):
            form.clean_image()

        oversized = SimpleUploadedFile(
            "banner.png", b"x" * (5 * 1024 * 1024 + 1), content_type="image/png",
        )
        form.cleaned_data = {"image": oversized}
        with self.assertRaises(ValidationError):
            form.clean_image()

    def test_video_thumbnail_rejects_unsupported_extension(self):
        thumbnail = SimpleUploadedFile(
            "thumbnail.svg", b"<svg></svg>", content_type="image/svg+xml",
        )
        form = AdvertiserVideoAdForm(user=self.advertiser)
        form.cleaned_data = {"thumbnail": thumbnail}
        with self.assertRaises(ValidationError):
            form.clean_thumbnail()

    def test_banner_form_only_offers_owned_draft_campaigns(self):
        own_draft = AdCampaign.objects.create(
            name="My draft creative", advertiser=self.advertiser,
            budget=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        approved = AdCampaign.objects.create(
            name="My approved creative", advertiser=self.advertiser,
            budget=Decimal("20000"), status="approved",
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        other_draft = AdCampaign.objects.create(
            name="Other advertiser draft", advertiser=self.other,
            budget=Decimal("30000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=4),
        )
        choices = list(
            AdvertiserBannerForm(user=self.advertiser).fields["campaign"].queryset
        )
        self.assertEqual([item.pk for item in choices], [own_draft.pk])
        self.assertNotIn(approved, choices)
        self.assertNotIn(other_draft, choices)



class ProductPromotionApiSafetyTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="promotion-api-owner", email="promotion-api-owner@example.com",
            password="Strong-password-123",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.store = SellerProfile.objects.create(
            user=self.owner, store_name="Promotion API Store",
            store_slug="promotion-api-store", status="verified",
        )
        self.category = Category.objects.create(
            name="Promotion API Category", slug="promotion-api-category",
        )
        self.campaign = AdCampaign.objects.create(
            name="Promotion API Draft", advertiser=self.owner,
            budget=Decimal("25000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
        )
        self.url = reverse("advertising-product-promotion-list")

    def make_product(self, name, slug, sku, status):
        return Product.objects.create(
            name=name, slug=slug, sku=sku, category=self.category,
            seller=self.store, price=Decimal("45000"), status=status,
        )

    def test_active_own_verified_store_product_can_be_promoted_but_stays_inactive(self):
        product = self.make_product(
            "Active promo product", "active-promo-product", "PROMO-ACTIVE-1", "active",
        )
        response = self.client.post(self.url, {
            "campaign": self.campaign.pk, "product": product.pk,
            "discount_type": "percentage", "discount_value": "10",
            "promotion_text": "Save today", "badge_text": "10% OFF",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        promotion = ProductPromotion.objects.get(pk=response.data["id"])
        self.assertFalse(promotion.active)

    def test_inactive_product_cannot_be_promoted_through_api(self):
        product = self.make_product(
            "Pending promo product", "pending-promo-product", "PROMO-PENDING-1", "pending",
        )
        response = self.client.post(self.url, {
            "campaign": self.campaign.pk, "product": product.pk,
            "discount_type": "percentage", "discount_value": "10",
            "promotion_text": "Save today", "badge_text": "10% OFF",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ProductPromotion.objects.filter(product=product).exists())


class AdvertisingUploadSecurityTests(TestCase):
    @staticmethod
    def png_upload(name="creative.png", size=(12, 8)):
        import io
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", size, (20, 80, 160)).save(buffer, format="PNG")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")

    def test_valid_png_image_is_accepted_and_rewound(self):
        from .upload_security import validate_image_upload

        upload = self.png_upload()
        validated = validate_image_upload(upload)
        self.assertIs(validated, upload)
        self.assertEqual(upload.tell(), 0)

    def test_legacy_media_file_inputs_are_disabled_until_quarantine_ui_exists(self):
        from .forms import (
            AdvertiserBannerForm, AdvertiserVideoAdForm,
            SecureBannerAdminForm, SecureSponsorshipAdminForm,
            SecureVideoAdAdminForm,
        )

        banner = AdvertiserBannerForm()
        video = AdvertiserVideoAdForm()
        self.assertTrue(banner.fields["image"].disabled)
        self.assertTrue(video.fields["video_file"].disabled)
        self.assertTrue(video.fields["thumbnail"].disabled)
        self.assertTrue(SecureBannerAdminForm().fields["image"].disabled)
        self.assertTrue(SecureVideoAdAdminForm().fields["video_file"].disabled)
        self.assertTrue(SecureVideoAdAdminForm().fields["thumbnail"].disabled)
        self.assertTrue(SecureSponsorshipAdminForm().fields["logo"].disabled)

    def test_legacy_advertiser_form_rejects_valid_direct_image_upload(self):
        """Valid image bytes must still pass through scan-gated quarantine."""
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .forms import AdvertiserBannerForm, SecureBannerAdminForm

        upload = self.png_upload()
        form = AdvertiserBannerForm(user=User.objects.create_user(
            username="direct-upload-owner", password="Strong-password-123",
        ))
        form.cleaned_data = {"image": upload}
        with self.assertRaises(DjangoValidationError):
            form.clean_image()

        admin_form = SecureBannerAdminForm()
        admin_form.cleaned_data = {"image": self.png_upload("admin.png")}
        with self.assertRaises(DjangoValidationError):
            admin_form.clean_image()

    def test_advertising_rest_serializer_rejects_direct_media_upload(self):
        from rest_framework.exceptions import ValidationError as DRFValidationError
        from .serializers import BannerSerializer, VideoAdSerializer, SponsorshipSerializer

        for serializer, field, upload in (
            (BannerSerializer(), "image", self.png_upload()),
            (VideoAdSerializer(), "thumbnail", self.png_upload("thumb.png")),
            (SponsorshipSerializer(), "logo", self.png_upload("logo.png")),
        ):
            with self.subTest(field=field):
                with self.assertRaises(DRFValidationError):
                    getattr(serializer, f"validate_{field}")(upload)

    def test_image_with_mismatched_extension_is_rejected(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .upload_security import validate_image_upload

        upload = self.png_upload(name="fake.jpg")
        with self.assertRaises(DjangoValidationError):
            validate_image_upload(upload)

    def test_non_image_disguised_as_png_is_rejected(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .upload_security import validate_image_upload

        upload = SimpleUploadedFile("fake.png", b"not-an-image")
        with self.assertRaises(DjangoValidationError):
            validate_image_upload(upload)

    def test_image_size_limit_is_enforced(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .upload_security import validate_image_upload

        upload = self.png_upload(size=(20, 20))
        with self.assertRaises(DjangoValidationError):
            validate_image_upload(upload, max_bytes=20)

    def test_valid_mp4_container_signature_is_accepted(self):
        from .upload_security import validate_video_upload

        upload = SimpleUploadedFile(
            "creative.mp4", b"\x00\x00\x00\x18ftypisom0000"
        )
        self.assertIs(validate_video_upload(upload), upload)
        self.assertEqual(upload.tell(), 0)

    def test_video_extension_and_content_must_match(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .upload_security import validate_video_upload

        upload = SimpleUploadedFile("fake.mp4", b"not-a-video-content")
        with self.assertRaises(DjangoValidationError):
            validate_video_upload(upload)

    def test_video_size_limit_is_enforced(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .upload_security import validate_video_upload

        upload = SimpleUploadedFile(
            "large.mp4", b"\x00\x00\x00\x18ftypisom0000"
        )
        with self.assertRaises(DjangoValidationError):
            validate_video_upload(upload, max_bytes=8)

    def test_advertising_rest_serializer_uses_image_validation(self):
        from rest_framework.exceptions import ValidationError as DRFValidationError
        from .serializers import BannerSerializer

        with self.assertRaises(DRFValidationError):
            BannerSerializer().validate_image(
                SimpleUploadedFile("fake.png", b"not-an-image")
            )

    def test_admin_upload_form_uses_content_validation(self):
        from .forms import SecureBannerAdminForm

        campaign = AdCampaign.objects.create(
            name="Secure upload campaign",
            advertiser=User.objects.create_user(
                username="secure-upload-advertiser",
                email="secure-upload@example.com",
                password="Strong-password-123",
            ),
            budget=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
        )
        form = SecureBannerAdminForm(data={
            "campaign": campaign.pk,
            "title": "Fake image",
            "link_url": "https://example.com",
            "size": "300x250",
            "placement": "header",
        }, files={"image": SimpleUploadedFile("fake.png", b"not-an-image")})
        self.assertFalse(form.is_valid())
        self.assertIn("image", form.errors)


class AdvertisingGeneralMediaLinkTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="media-advertiser", email="media-advertiser@example.com",
            password="Strong-password-123",
        )
        self.campaign = AdCampaign.objects.create(
            name="Quarantine integration", advertiser=self.owner,
            budget=Decimal("50000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=7),
        )

    def make_asset(self, asset_type):
        from integrations.models import GeneralMediaAsset

        return GeneralMediaAsset.objects.create(
            asset_type=asset_type,
            storage_backend="s3-media-quarantine",
            private_object_key=f"media-quarantine/{asset_type}-asset",
            sha256_checksum="a" * 64,
            content_type="image/png" if asset_type != "ad_video" else "video/mp4",
            file_size_bytes=128,
        )

    def test_existing_legacy_creatives_remain_valid_without_quarantine_links(self):
        banner = Banner.objects.create(
            campaign=self.campaign, title="Legacy banner",
            image="ads/legacy-banner.png", link_url="https://example.com",
            placement="header",
        )
        video = VideoAd.objects.create(
            campaign=self.campaign, title="Legacy video",
            description="Existing creative", video_file="ads/legacy.mp4",
            thumbnail="ads/legacy-thumb.png", duration_seconds=15,
            placement="homepage",
        )
        sponsorship = Sponsorship.objects.create(
            sponsor=self.owner, content_type="video", content_id=1,
            title="Legacy sponsor", description="Existing sponsorship",
            logo="sponsorships/legacy.png", link_url="https://example.com",
            amount=Decimal("10000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=7),
        )
        self.assertIsNone(banner.media_asset_id)
        self.assertIsNone(video.video_media_asset_id)
        self.assertIsNone(video.thumbnail_media_asset_id)
        self.assertIsNone(sponsorship.logo_media_asset_id)

    def test_quarantined_asset_can_be_linked_to_banner(self):
        asset = self.make_asset("ad_banner")
        banner = Banner.objects.create(
            campaign=self.campaign, title="Linked banner",
            image="ads/legacy-fallback.png", media_asset=asset,
            link_url="https://example.com", placement="header",
        )
        self.assertEqual(banner.media_asset_id, asset.pk)

    def test_linked_asset_cannot_be_deleted(self):
        from django.db.models.deletion import ProtectedError

        asset = self.make_asset("ad_banner")
        Banner.objects.create(
            campaign=self.campaign, title="Protected banner",
            image="ads/legacy-fallback.png", media_asset=asset,
            link_url="https://example.com", placement="header",
        )
        with self.assertRaises(ProtectedError):
            asset.delete()

    def test_one_asset_cannot_be_attached_to_two_banners(self):
        from django.db import IntegrityError, transaction

        asset = self.make_asset("ad_banner")
        Banner.objects.create(
            campaign=self.campaign, title="First banner",
            image="ads/first.png", media_asset=asset,
            link_url="https://example.com", placement="header",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Banner.objects.create(
                campaign=self.campaign, title="Second banner",
                image="ads/second.png", media_asset=asset,
                link_url="https://example.com", placement="footer",
            )

    def test_advertiser_serializers_cannot_write_quarantine_links(self):
        from .serializers import BannerSerializer, VideoAdSerializer, SponsorshipSerializer

        self.assertTrue(BannerSerializer().fields["media_asset"].read_only)
        self.assertTrue(VideoAdSerializer().fields["video_media_asset"].read_only)
        self.assertTrue(VideoAdSerializer().fields["thumbnail_media_asset"].read_only)
        self.assertTrue(SponsorshipSerializer().fields["logo_media_asset"].read_only)


class AdvertisingGeneralMediaAttachmentServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="attachment-owner", email="attachment-owner@example.com",
            password="Strong-password-123",
        )
        self.other = User.objects.create_user(
            username="attachment-other", email="attachment-other@example.com",
            password="Strong-password-123",
        )
        self.campaign = AdCampaign.objects.create(
            name="Media attachment campaign", advertiser=self.owner,
            budget=Decimal("25000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=10),
        )
        self.banner = Banner.objects.create(
            campaign=self.campaign, title="Draft banner",
            image="ads/legacy.png", link_url="https://example.com",
            placement="header",
        )

    def make_asset(self, *, owner=None, asset_type="ad_banner", content_type="image/png", state="queued"):
        from integrations.models import GeneralMediaAsset

        return GeneralMediaAsset.objects.create(
            asset_type=asset_type, storage_backend="s3-media-quarantine",
            private_object_key=f"media-quarantine/{asset_type}-{User.objects.count()}-{state}-{__import__('uuid').uuid4().hex}",
            sha256_checksum="b" * 64, content_type=content_type,
            file_size_bytes=256, processing_status=state,
            owner=owner or self.owner, created_by=owner or self.owner,
        )

    def attach(self, asset, *, actor=None, creative=None, slot="banner_image", creative_type="banner"):
        from .general_media import attach_general_media_to_advertising

        return attach_general_media_to_advertising(
            asset.pk, actor=actor or self.owner,
            creative_type=creative_type, creative_id=(creative or self.banner).pk,
            slot=slot,
        )

    def test_owner_can_attach_owned_quarantined_asset_to_draft_banner(self):
        asset = self.make_asset()
        result = self.attach(asset)
        result.refresh_from_db()
        asset.refresh_from_db()
        self.assertEqual(result.media_asset_id, asset.pk)
        self.assertEqual(asset.parent_type, "advertising.banner")
        self.assertEqual(asset.parent_id, self.banner.pk)
        self.assertEqual(asset.processing_status, "queued")

    def test_other_advertiser_cannot_attach_to_someone_elses_banner(self):
        from django.core.exceptions import PermissionDenied

        asset = self.make_asset()
        with self.assertRaises(PermissionDenied):
            self.attach(asset, actor=self.other)

    def test_staff_cannot_attach_asset_owned_by_another_advertiser(self):
        from django.core.exceptions import PermissionDenied

        staff = User.objects.create_user(
            username="attachment-staff", email="attachment-staff@example.com",
            password="Strong-password-123", is_staff=True,
        )
        asset = self.make_asset(owner=self.other)
        with self.assertRaises(PermissionDenied):
            self.attach(asset, actor=staff)

    def test_wrong_asset_category_is_rejected(self):
        from django.core.exceptions import ValidationError

        asset = self.make_asset(asset_type="ad_thumbnail")
        with self.assertRaises(ValidationError):
            self.attach(asset)

    def test_wrong_content_type_is_rejected(self):
        from django.core.exceptions import ValidationError

        asset = self.make_asset(content_type="video/mp4")
        with self.assertRaises(ValidationError):
            self.attach(asset)

    def test_infected_asset_is_rejected(self):
        from django.core.exceptions import ValidationError

        asset = self.make_asset(state="infected")
        with self.assertRaises(ValidationError):
            self.attach(asset)

    def test_submitted_campaign_cannot_change_creative_media(self):
        from django.core.exceptions import ValidationError

        self.campaign.status = "pending_review"
        self.campaign.save(update_fields=("status",))
        asset = self.make_asset()
        with self.assertRaises(ValidationError):
            self.attach(asset)

    def test_active_banner_cannot_change_media(self):
        from django.core.exceptions import ValidationError

        self.banner.active = True
        self.banner.save(update_fields=("active",))
        asset = self.make_asset()
        with self.assertRaises(ValidationError):
            self.attach(asset)

    def test_existing_asset_parent_cannot_be_reassigned(self):
        from django.core.exceptions import ValidationError

        asset = self.make_asset()
        asset.parent_type = "advertising.banner"
        asset.parent_id = 999999
        asset.save(update_fields=("parent_type", "parent_id"))
        with self.assertRaises(ValidationError):
            self.attach(asset)

    def test_replacing_existing_media_requires_separate_workflow(self):
        from django.core.exceptions import ValidationError

        first = self.make_asset()
        self.attach(first)
        second = self.make_asset()
        with self.assertRaises(ValidationError):
            self.attach(second)


    def test_owner_scoped_api_attaches_asset_but_keeps_it_private(self):
        asset = self.make_asset()
        client = APIClient()
        client.force_authenticate(user=self.owner)
        response = client.post(
            reverse("advertising-banner-attach-media", args=[self.banner.pk]),
            {"asset_id": asset.pk}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["processing_status"], "queued")
        self.assertIn("remains private", response.data["detail"])
        self.assertNotIn("private_object_key", response.data)
        self.banner.refresh_from_db()
        self.assertEqual(self.banner.media_asset_id, asset.pk)

    def test_owner_scoped_api_denies_another_advertiser(self):
        asset = self.make_asset()
        client = APIClient()
        client.force_authenticate(user=self.other)
        response = client.post(
            reverse("advertising-banner-attach-media", args=[self.banner.pk]),
            {"asset_id": asset.pk}, format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.banner.refresh_from_db()
        self.assertIsNone(self.banner.media_asset_id)

    def test_video_and_sponsorship_slots_use_their_own_asset_types(self):
        video = VideoAd.objects.create(
            campaign=self.campaign, title="Draft video", description="Video creative",
            video_file="ads/legacy.mp4", thumbnail="ads/legacy-thumb.png",
            duration_seconds=20, placement="homepage",
        )
        video_asset = self.make_asset(asset_type="ad_video", content_type="video/mp4")
        thumbnail_asset = self.make_asset(asset_type="ad_thumbnail")
        self.attach(video_asset, creative=video, slot="video_file", creative_type="videoad")
        self.attach(thumbnail_asset, creative=video, slot="video_thumbnail", creative_type="videoad")
        video.refresh_from_db()
        self.assertEqual(video.video_media_asset_id, video_asset.pk)
        self.assertEqual(video.thumbnail_media_asset_id, thumbnail_asset.pk)

        sponsorship = Sponsorship.objects.create(
            sponsor=self.owner, content_type="video", content_id=42,
            title="Draft sponsorship", description="Sponsor placement",
            logo="sponsorships/legacy.png", link_url="https://example.com",
            amount=Decimal("15000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=10),
        )
        logo_asset = self.make_asset(asset_type="sponsor_logo")
        self.attach(
            logo_asset, creative=sponsorship, slot="sponsor_logo",
            creative_type="sponsorship",
        )
        sponsorship.refresh_from_db()
        self.assertEqual(sponsorship.logo_media_asset_id, logo_asset.pk)


    def test_upload_api_fails_closed_when_storage_or_scanning_is_disabled(self):
        from django.test import override_settings
        from unittest.mock import patch

        client = APIClient()
        client.force_authenticate(user=self.owner)
        with override_settings(ETG_MEDIA_STORAGE_ENABLED=False, ETG_MEDIA_SCAN_ENABLED=False):
            with patch(
                "integrations.general_media_storage.store_quarantined_general_media_upload"
            ) as store_upload:
                response = client.post(
                    reverse("advertising-banner-upload-media", args=[self.banner.pk]),
                    {"file": SimpleUploadedFile("banner.png", b"fake-image")},
                    format="multipart",
                )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("asset_id", response.data)
        store_upload.assert_not_called()

    def test_upload_api_sends_file_to_private_quarantine_and_attaches_it(self):
        from django.test import override_settings
        from unittest.mock import patch

        asset = self.make_asset()
        client = APIClient()
        client.force_authenticate(user=self.owner)
        with override_settings(ETG_MEDIA_STORAGE_ENABLED=True, ETG_MEDIA_SCAN_ENABLED=True):
            with patch(
                "integrations.general_media_storage.store_quarantined_general_media_upload",
                return_value=asset,
            ) as store_upload:
                response = client.post(
                    reverse("advertising-banner-upload-media", args=[self.banner.pk]),
                    {"file": SimpleUploadedFile("banner.png", b"test-image-bytes")},
                    format="multipart",
                )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["asset_id"], asset.pk)
        self.assertEqual(response.data["processing_status"], "queued")
        store_upload.assert_called_once()
        self.banner.refresh_from_db()
        self.assertEqual(self.banner.media_asset_id, asset.pk)


    def test_active_sponsorship_with_quarantine_logo_uses_controlled_delivery_path(self):
        asset = self.make_asset(asset_type="sponsor_logo")
        linked = Sponsorship.objects.create(
            sponsor=self.owner, content_type="video", content_id=99,
            title="Quarantine-backed logo", description="Delivered only after release",
            logo="sponsorships/legacy-hidden.png", logo_media_asset=asset,
            link_url="https://example.com", amount=Decimal("10000"),
            start_date=timezone.now() - timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5), active=True,
        )
        client = APIClient()
        client.force_authenticate(user=self.owner)
        response = client.get(reverse("advertising-sponsorship-active"))
        self.assertEqual(response.status_code, 200)
        item = next(item for item in response.data if item["id"] == linked.pk)
        self.assertEqual(
            item["logo"],
            reverse("public_advertising_media", kwargs={
                "creative_type": "sponsorship", "creative_id": linked.pk, "slot": "logo",
            }),
        )


class PublicAdvertisingMediaDeliveryTests(TestCase):
    def setUp(self):
        from integrations.models import GeneralMediaAsset

        self.owner = User.objects.create_user(
            username="public-ad-owner", email="public-ad-owner@example.com",
            password="Strong-password-123",
        )
        self.staff = User.objects.create_user(
            username="public-ad-reviewer", email="public-ad-reviewer@example.com",
            password="Strong-password-123", is_staff=True,
        )
        now = timezone.now()
        self.campaign = AdCampaign.objects.create(
            name="Public media campaign", advertiser=self.owner,
            budget=Decimal("50000"), status="active",
            start_date=now - timedelta(hours=1),
            end_date=now + timedelta(days=2),
        )
        AdCampaignInvoice.objects.create(
            campaign=self.campaign, amount=Decimal("50000"), currency="UGX",
            status=AdCampaignInvoice.Status.PAID,
            payment_method="bank_transfer", payment_reference="PUB-MEDIA-RECEIPT",
            issued_by=self.owner, verified_by=self.staff, verified_at=now,
        )
        self.asset = GeneralMediaAsset.objects.create(
            asset_type="ad_banner", storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/public-banner",
            sha256_checksum="d" * 64, content_type="image/png",
            file_size_bytes=8, processing_status="released",
            moderation_status="approved", scanner_name="ClamAV",
            scan_reference="scan-public-001", scanned_at=now,
            moderation_reviewed_by=self.staff, moderation_reviewed_at=now,
            released_at=now, owner=self.owner, created_by=self.owner,
        )
        self.banner = Banner.objects.create(
            campaign=self.campaign, title="Public banner",
            image="ads/legacy-fallback.png", media_asset=self.asset,
            link_url="https://example.com", placement="header", active=True,
        )

    def storage_client(self, *, etag='"verified-etag"', checksum=None, length=8):
        from io import BytesIO
        from unittest.mock import Mock

        client = Mock()
        client.head_object.return_value = {
            "ContentLength": length, "ETag": etag,
            "Metadata": {"sha256": checksum or self.asset.sha256_checksum, "detected-content-type": self.asset.content_type},
        }
        client.get_object.return_value = {"Body": BytesIO(b"12345678")}
        return client

    def test_anonymous_customer_can_stream_only_fully_released_active_paid_banner(self):
        from unittest.mock import patch
        client = self.storage_client()
        with patch("advertising.general_media_delivery._build_s3_client", return_value=client), patch(
            "advertising.general_media_delivery.verify_general_media_storage",
            return_value={"ready": True},
        ):
            response = self.client.get(reverse(
                "public_advertising_media",
                kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
            ))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "image/png")
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
            self.assertEqual(response["Cache-Control"], "private, no-store, max-age=0")
            self.assertEqual(b"".join(response.streaming_content), b"12345678")
        from integrations.models import GeneralMediaPublicAccessEvent
        self.assertEqual(GeneralMediaPublicAccessEvent.objects.filter(
            asset=self.asset, creative_id=self.banner.pk, slot="image",
        ).count(), 1)
        client.get_object.assert_called_once()

    def test_unreleased_media_is_not_served_or_audited(self):
        from integrations.models import GeneralMediaAsset, GeneralMediaPublicAccessEvent
        from unittest.mock import patch

        self.asset.processing_status = GeneralMediaAsset.ProcessingStatus.CLEAN
        self.asset.released_at = None
        self.asset.save(update_fields=["processing_status", "released_at"])
        with patch("advertising.general_media_delivery._build_s3_client") as build:
            response = self.client.get(reverse(
                "public_advertising_media",
                kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
            ))
        self.assertEqual(response.status_code, 404)
        build.assert_not_called()
        self.assertFalse(GeneralMediaPublicAccessEvent.objects.exists())

    def test_missing_etag_or_integrity_mismatch_fails_closed(self):
        from integrations.models import GeneralMediaPublicAccessEvent
        from unittest.mock import patch

        for client in (self.storage_client(etag=""), self.storage_client(checksum="e" * 64)):
            with patch("advertising.general_media_delivery._build_s3_client", return_value=client), patch(
                "advertising.general_media_delivery.verify_general_media_storage",
                return_value={"ready": True},
            ):
                response = self.client.get(reverse(
                    "public_advertising_media",
                    kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
                ))
            self.assertEqual(response.status_code, 404)
            client.get_object.assert_not_called()
        self.assertFalse(GeneralMediaPublicAccessEvent.objects.exists())

    def test_stored_content_type_metadata_mismatch_fails_closed(self):
        from unittest.mock import patch
        client = self.storage_client()
        client.head_object.return_value["Metadata"]["detected-content-type"] = "image/jpeg"
        with patch("advertising.general_media_delivery._build_s3_client", return_value=client), patch(
            "advertising.general_media_delivery.verify_general_media_storage",
            return_value={"ready": True},
        ):
            response = self.client.get(reverse(
                "public_advertising_media",
                kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
            ))
        self.assertEqual(response.status_code, 404)
        client.get_object.assert_not_called()

    def test_paused_or_unpaid_campaign_is_not_public(self):
        from unittest.mock import patch
        self.campaign.status = "paused"
        self.campaign.save(update_fields=["status"])
        with patch("advertising.general_media_delivery._build_s3_client") as build:
            response = self.client.get(reverse(
                "public_advertising_media",
                kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
            ))
        self.assertEqual(response.status_code, 404)
        build.assert_not_called()

    def test_unpaid_or_out_of_window_campaign_is_not_public(self):
        from unittest.mock import patch
        self.campaign.invoice.status = AdCampaignInvoice.Status.PENDING
        self.campaign.invoice.save(update_fields=["status"])
        with patch("advertising.general_media_delivery._build_s3_client") as build:
            response = self.client.get(reverse(
                "public_advertising_media",
                kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
            ))
        self.assertEqual(response.status_code, 404)
        build.assert_not_called()
        self.campaign.invoice.status = AdCampaignInvoice.Status.PAID
        self.campaign.invoice.save(update_fields=["status"])
        self.campaign.end_date = timezone.now() - timedelta(minutes=1)
        self.campaign.save(update_fields=["end_date"])
        with patch("advertising.general_media_delivery._build_s3_client") as build:
            response = self.client.get(reverse(
                "public_advertising_media",
                kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
            ))
        self.assertEqual(response.status_code, 404)
        build.assert_not_called()

    def test_public_media_endpoint_rejects_non_get_requests(self):
        response = self.client.post(reverse(
            "public_advertising_media",
            kwargs={"creative_type": "banner", "creative_id": self.banner.pk, "slot": "image"},
        ))
        self.assertEqual(response.status_code, 405)

    def test_wrong_slot_and_unknown_creative_are_not_public(self):
        from advertising.general_media_delivery import (
            AdvertisingMediaDeliveryError, open_public_advertising_media,
        )
        with self.assertRaises(AdvertisingMediaDeliveryError):
            open_public_advertising_media("banner", self.banner.pk, "logo", client=object())
        with self.assertRaises(AdvertisingMediaDeliveryError):
            open_public_advertising_media("banner", 999999, "image", client=object())

class AdvertisingVideoByteRangeParserTests(TestCase):
    def test_oversized_byte_range_header_is_rejected_without_regex_processing(self):
        from .general_media_delivery import (
            AdvertisingMediaRangeNotSatisfiable, _parse_single_byte_range,
        )
        with self.assertRaises(AdvertisingMediaRangeNotSatisfiable):
            _parse_single_byte_range("bytes=" + ("9" * 10000) + "-", 100000)

    def test_parses_closed_open_and_suffix_ranges(self):
        from .general_media_delivery import _parse_single_byte_range

        self.assertEqual(_parse_single_byte_range("bytes=2-5", 10), (2, 5))
        self.assertEqual(_parse_single_byte_range("bytes=7-", 10), (7, 9))
        self.assertEqual(_parse_single_byte_range("bytes=-3", 10), (7, 9))
        self.assertIsNone(_parse_single_byte_range(None, 10))

    def test_rejects_invalid_or_multiple_ranges(self):
        from .general_media_delivery import (
            AdvertisingMediaDeliveryError, _parse_single_byte_range,
        )

        for value in ("items=0-1", "bytes=1-2,4-5", "bytes=-0", "bytes=10-", "bytes=5-2", "bytes=abc-def"):
            with self.subTest(value=value):
                with self.assertRaises(AdvertisingMediaDeliveryError):
                    _parse_single_byte_range(value, 10)

    def test_unsatisfiable_range_error_carries_asset_size_for_http_416(self):
        from .general_media_delivery import (
            AdvertisingMediaRangeNotSatisfiable, _parse_single_byte_range,
        )

        with self.assertRaises(AdvertisingMediaRangeNotSatisfiable) as caught:
            _parse_single_byte_range("bytes=99-", 10)
        self.assertEqual(caught.exception.size, 10)

class AdvertisingMediaAccessAuditCentreTests(TestCase):
    def setUp(self):
        from integrations.models import GeneralMediaAsset, GeneralMediaPublicAccessEvent

        self.staff = User.objects.create_user(
            username="media-audit-staff", email="media-audit-staff@example.test",
            password="Strong-password-123", is_staff=True,
        )
        grant_advertising_supervisor(self.staff)
        self.asset = GeneralMediaAsset.objects.create(
            asset_type="ad_banner", storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/audit-centre",
            sha256_checksum="a" * 64, content_type="image/png",
            file_size_bytes=32, processing_status="released",
            moderation_status="approved",
        )
        GeneralMediaPublicAccessEvent.objects.create(
            asset=self.asset, creative_type="banner",
            creative_id=77, slot="image",
        )

    def test_ordinary_staff_cannot_view_advertising_audit(self):
        ordinary = User.objects.create_user(
            username="media-audit-unscoped-staff",
            password="Strong-password-123", is_staff=True,
        )
        self.client.force_login(ordinary)
        self.assertEqual(
            self.client.get(reverse("advertising_media_access_audit")).status_code,
            302,
        )

    def test_staff_can_view_limited_audit_metadata(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("advertising_media_access_audit"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Media access audit")
        self.assertContains(response, "Banner #77")
        self.assertContains(response, "All recorded deliveries")
        self.assertNotContains(response, "media-quarantine/audit-centre")
        self.assertNotContains(response, "sha256")

    def test_non_staff_cannot_view_audit_centre(self):
        customer = User.objects.create_user(
            username="media-audit-customer", email="media-audit-customer@example.test",
            password="Strong-password-123",
        )
        self.client.force_login(customer)
        response = self.client.get(reverse("advertising_media_access_audit"))
        self.assertEqual(response.status_code, 302)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("advertising_media_access_audit"))
        self.assertEqual(response.status_code, 302)

    def test_filters_are_bounded_to_known_choices_and_show_latest_100(self):
        self.client.force_login(self.staff)
        response = self.client.get(
            reverse("advertising_media_access_audit"),
            {"creative_type": "banner", "slot": "image"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["filtered_count"], 1)
        self.assertEqual(len(response.context["events"]), 1)



class AdvertisingPublicMediaViewRangeTests(TestCase):
    def test_video_range_returns_206_and_closes_stream(self):
        # S3 applies the Range request and returns only the selected bytes.
        body = io.BytesIO(b"2345")
        asset = SimpleNamespace(content_type="video/mp4", file_size_bytes=10)
        with patch(
            "advertising.general_media_delivery.open_public_advertising_media",
            return_value=(asset, body, (2, 5)),
        ):
            response = self.client.get(
                reverse(
                    "public_advertising_media",
                    kwargs={"creative_type": "videoad", "creative_id": 42, "slot": "video_file"},
                ),
                HTTP_RANGE="bytes=2-5",
            )
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response["Content-Range"], "bytes 2-5/10")
            self.assertEqual(response["Content-Length"], "4")
            self.assertEqual(response["Accept-Ranges"], "bytes")
            self.assertEqual(b"".join(response.streaming_content), b"2345")
            response.close()
            self.assertTrue(body.closed)

    def test_unsatisfiable_range_returns_416_with_total_size(self):
        from .general_media_delivery import AdvertisingMediaRangeNotSatisfiable

        with patch(
            "advertising.general_media_delivery.open_public_advertising_media",
            side_effect=AdvertisingMediaRangeNotSatisfiable(10),
        ):
            response = self.client.get(
                reverse(
                    "public_advertising_media",
                    kwargs={"creative_type": "videoad", "creative_id": 42, "slot": "video_file"},
                ),
                HTTP_RANGE="bytes=99-",
            )
        self.assertEqual(response.status_code, 416)
        self.assertEqual(response["Content-Range"], "bytes */10")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", response["Cache-Control"])

    def test_tiff_upload_is_rejected(self):
        """TIFF is outside the supported image allow-list."""
        import io
        from PIL import Image
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .upload_security import validate_image_upload

        buffer = io.BytesIO()
        Image.new("RGB", (4, 4), (10, 20, 30)).save(buffer, format="TIFF")
        upload = SimpleUploadedFile("not-supported.tiff", buffer.getvalue())
        with self.assertRaises(DjangoValidationError):
            validate_image_upload(upload)
