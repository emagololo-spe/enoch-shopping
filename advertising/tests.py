from datetime import timedelta
from decimal import Decimal

from django.contrib.admin.models import LogEntry
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from users.models import User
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
