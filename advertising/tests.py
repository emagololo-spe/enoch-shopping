from datetime import timedelta
from decimal import Decimal

from django.contrib.admin import AdminSite
from django.contrib.admin.models import LogEntry
from django.test import RequestFactory
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from django.utils import timezone

from users.models import User
from .admin import AdCampaignAdmin
from .models import AdCampaign
from .services import pause_campaign, review_campaign, submit_campaign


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
        self.campaign = AdCampaign.objects.create(
            name="Uganda launch", advertiser=self.advertiser,
            budget=Decimal("100000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=8),
        )

    def test_advertiser_submits_campaign_for_review(self):
        result = submit_campaign(self.campaign, self.advertiser)
        self.assertEqual(result.status, "pending_review")

    def test_other_advertiser_cannot_submit_campaign(self):
        other = User.objects.create_user(username="other", password="Strong-password-123")
        with self.assertRaises(PermissionDenied):
            submit_campaign(self.campaign, other)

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
        self.campaign = AdCampaign.objects.create(
            name="API campaign", advertiser=self.advertiser,
            budget=Decimal("50000"),
            start_date=timezone.now() + timedelta(days=1),
            end_date=timezone.now() + timedelta(days=5),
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
