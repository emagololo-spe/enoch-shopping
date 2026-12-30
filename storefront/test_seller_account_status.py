from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from sellers.models import SellerAppeal, SellerAppealEvent, SellerProfile, SellerVerificationEvent
from notifications.models import Notification


User = get_user_model()


class SellerAccountStatusPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="seller-status-owner",
            email="seller-status@example.test",
            password="safe-test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Status Test Store",
            store_slug="status-test-store",
            status=SellerProfile.Status.PENDING,
        )
        self.url = reverse("storefront:seller_account_status")

    def test_status_page_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_seller_can_view_own_pending_application_and_decision_history(self):
        SellerVerificationEvent.objects.create(
            seller=self.seller,
            actor=self.user,
            previous_status="",
            new_status=SellerProfile.Status.PENDING,
            reason="Application received and queued for review.",
        )
        self.client.login(username="seller-status-owner", password="safe-test-password-123")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending verification")
        self.assertContains(response, "Application received and queued for review.")

    def test_suspended_seller_can_submit_one_appeal_and_view_history(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        self.client.login(username="seller-status-owner", password="safe-test-password-123")
        response = self.client.post(self.url, {
            "reason": "I have supplied clarification and request a review.",
            "evidence_reference": "APPEAL-REF-2026-01",
        })
        self.assertRedirects(response, self.url)
        appeal = SellerAppeal.objects.get(seller=self.seller)
        self.assertEqual(appeal.submitted_by, self.user)
        self.assertEqual(appeal.status, SellerAppeal.Status.SUBMITTED)
        self.assertEqual(SellerAppealEvent.objects.filter(appeal=appeal).count(), 1)
        Notification.objects.create(
            user=self.user, title="Seller appeal update",
            message="Your appeal is now in review.",
            notification_type="account", kind="account",
            related_id=appeal.pk, related_type="seller_appeal",
        )
        page = self.client.get(self.url)
        self.assertContains(page, "You already have an open appeal")
        self.assertContains(page, "I have supplied clarification and request a review.")
        self.assertContains(page, "Your appeal is now in review.")

    def test_private_evidence_upload_is_not_offered_until_storage_and_scanning_are_enabled(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.user,
            reason="Please review my seller suspension.",
        )
        self.client.login(username="seller-status-owner", password="safe-test-password-123")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Private evidence uploads are not enabled yet")
        self.assertNotContains(response, "Upload privately for review")

    def test_verified_seller_can_open_seller_centre_from_status_page(self):
        self.seller.status = SellerProfile.Status.VERIFIED
        self.seller.save(update_fields=["status"])
        self.client.login(username="seller-status-owner", password="safe-test-password-123")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("storefront:seller_dashboard"))
