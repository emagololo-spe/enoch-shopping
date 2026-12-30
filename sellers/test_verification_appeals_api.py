from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from sellers.models import (
    SellerAppeal, SellerAppealEvent, SellerProfile, SellerVerificationEvent,
)
from notifications.models import Notification


User = get_user_model()


class SellerVerificationAndAppealApiTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="seller-review-owner", email="seller-review-owner@example.test",
            password="test-password-123",
        )
        self.seller_user = User.objects.create_user(
            username="seller-review-user", email="seller-review-user@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Review Store",
            store_slug="review-store", status=SellerProfile.Status.PENDING,
        )

    def test_only_group_owner_can_verify_and_all_checks_are_required(self):
        self.client.force_authenticate(self.seller_user)
        payload = {
            "reason": "Application evidence reviewed.",
            "evidence_reference": "CASE-SELLER-001",
            "identity_checked": True,
            "business_checked": True,
            "contact_checked": True,
            "location_checked": True,
        }
        denied = self.client.post(
            f"/api/sellers/{self.seller.pk}/verify-seller/", payload, format="json",
        )
        self.assertEqual(denied.status_code, 403)
        self.client.force_authenticate(self.owner)
        incomplete = dict(payload, location_checked=False)
        rejected = self.client.post(
            f"/api/sellers/{self.seller.pk}/verify-seller/", incomplete, format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)
        verified = self.client.post(
            f"/api/sellers/{self.seller.pk}/verify-seller/", payload, format="json",
        )
        self.assertEqual(verified.status_code, 200, verified.data)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.VERIFIED)
        event = SellerVerificationEvent.objects.get(seller=self.seller)
        self.assertTrue(
            event.identity_checked and event.business_checked
            and event.contact_checked and event.location_checked
        )
        notice = Notification.objects.get(user=self.seller_user, related_type="seller_profile")
        self.assertEqual(notice.notification_type, "account")
        self.assertIn("verified", notice.message.lower())

    def test_group_owner_can_suspend_verified_seller_with_reason_and_evidence(self):
        self.seller.status = SellerProfile.Status.VERIFIED
        self.seller.save(update_fields=["status"])
        self.client.force_authenticate(self.owner)
        response = self.client.post(
            f"/api/sellers/{self.seller.pk}/suspend-seller/",
            {"reason": "Repeated policy breach confirmed.",
             "evidence_reference": "SELLER-CASE-009"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.SUSPENDED)
        event = SellerVerificationEvent.objects.get(seller=self.seller)
        self.assertEqual(event.new_status, SellerProfile.Status.SUSPENDED)
        self.assertEqual(event.evidence_reference, "SELLER-CASE-009")
        notice = Notification.objects.get(user=self.seller_user, related_type="seller_profile")
        self.assertIn("suspended", notice.message.lower())

    def test_suspended_seller_can_submit_appeal_and_owner_can_reinstate(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        self.client.force_authenticate(self.seller_user)
        response = self.client.post(
            f"/api/sellers/{self.seller.pk}/submit-appeal/",
            {"reason": "I have supplied the requested clarification.", "evidence_reference": "APPEAL-CASE-01"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        appeal = SellerAppeal.objects.get(seller=self.seller)
        self.client.force_authenticate(self.owner)
        reviewed = self.client.post(
            f"/api/sellers/{self.seller.pk}/review-appeal/",
            {
                "appeal_id": appeal.pk,
                "outcome": SellerAppeal.Status.REINSTATED,
                "note": "Evidence reviewed; reinstatement approved.",
                "verification_evidence_reference": "REVERIFY-CASE-001",
                "identity_checked": True,
                "business_checked": True,
                "contact_checked": True,
                "location_checked": True,
            },
            format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.seller.refresh_from_db()
        appeal.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.VERIFIED)
        self.assertEqual(appeal.status, SellerAppeal.Status.REINSTATED)
        self.assertEqual(SellerAppealEvent.objects.filter(appeal=appeal).count(), 2)
        verification = SellerVerificationEvent.objects.filter(
            seller=self.seller, new_status=SellerProfile.Status.VERIFIED
        ).latest("created_at")
        self.assertEqual(verification.evidence_reference, "REVERIFY-CASE-001")
        self.assertTrue(
            verification.identity_checked and verification.business_checked
            and verification.contact_checked and verification.location_checked
        )
        notice = Notification.objects.get(user=self.seller_user, related_type="seller_appeal")
        self.assertIn("reinstated", notice.message.lower())

    def test_seller_cannot_read_another_sellers_appeal(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Request reconsideration.",
        )
        other = User.objects.create_user(
            username="other-appeal-user", email="other-appeal@example.test",
            password="test-password-123",
        )
        self.client.force_authenticate(other)
        response = self.client.get(f"/api/sellers/{self.seller.pk}/appeals/")
        self.assertIn(response.status_code, (403, 404))

    def test_only_one_open_appeal_per_seller(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="First appeal.",
        )
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            SellerAppeal.objects.create(
                seller=self.seller, submitted_by=self.seller_user,
                reason="Duplicate open appeal.",
            )
