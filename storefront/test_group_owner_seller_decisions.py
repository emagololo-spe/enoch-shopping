from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from sellers.models import SellerAppeal, SellerProfile, SellerVerificationEvent


User = get_user_model()


class GroupOwnerSellerDecisionCentreTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="decision-owner", email="decision-owner@example.test",
            password="StrongPass!234",
        )
        self.staff = User.objects.create_user(
            username="decision-staff", email="decision-staff@example.test",
            password="StrongPass!234", is_staff=True,
        )
        self.seller_user = User.objects.create_user(
            username="decision-seller", email="decision-seller@example.test",
            password="StrongPass!234",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Decision Centre Store",
            store_slug="decision-centre-store", status=SellerProfile.Status.PENDING,
        )
        self.url = reverse(
            "storefront:staff_seller_case_decision", args=[self.seller.pk]
        )
        self.case_url = reverse(
            "storefront:staff_seller_case_detail", args=[self.seller.pk]
        )

    def test_only_group_owner_can_make_final_decisions(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {
            "action": "verify", "reason": "Reviewed", "evidence_reference": "CASE-1",
            "identity_checked": "on", "business_checked": "on",
            "contact_checked": "on", "location_checked": "on",
        })
        self.assertEqual(response.status_code, 403)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)

    def test_pending_seller_verification_requires_all_four_checks(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "verify", "reason": "Identity and business reviewed",
            "evidence_reference": "CASE-VERIFY-1", "identity_checked": "on",
            "business_checked": "on", "contact_checked": "on",
        })
        self.assertRedirects(response, self.case_url)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(SellerVerificationEvent.objects.filter(seller=self.seller).count(), 0)

    def test_owner_can_verify_after_all_checks_and_reason(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "verify", "reason": "All seller checks completed",
            "evidence_reference": "CASE-VERIFY-2", "identity_checked": "on",
            "business_checked": "on", "contact_checked": "on", "location_checked": "on",
        })
        self.assertRedirects(response, self.case_url)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.VERIFIED)
        event = SellerVerificationEvent.objects.get(seller=self.seller)
        self.assertEqual(event.actor, self.owner)
        self.assertTrue(all((event.identity_checked, event.business_checked, event.contact_checked, event.location_checked)))

    def test_owner_can_suspend_verified_seller_with_reason_and_evidence(self):
        self.seller.status = SellerProfile.Status.VERIFIED
        self.seller.save(update_fields=["status"])
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "suspend", "reason": "Documented policy breach",
            "evidence_reference": "CASE-SUSPEND-1",
        })
        self.assertRedirects(response, self.case_url)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.SUSPENDED)
        self.assertEqual(
            SellerVerificationEvent.objects.filter(
                seller=self.seller, new_status=SellerProfile.Status.SUSPENDED
            ).count(), 1,
        )

    def test_appeal_reinstatement_requires_fresh_four_part_checks(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Please reconsider the suspension.",
        )
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "appeal", "appeal_id": appeal.pk, "outcome": "reinstated",
            "reason": "Reinvestigation supports reinstatement.",
            "evidence_reference": "CASE-REINSTATE-1",
            "identity_checked": "on", "business_checked": "on",
            "contact_checked": "on",
        })
        self.assertRedirects(response, self.case_url)
        self.seller.refresh_from_db()
        appeal.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.SUSPENDED)
        self.assertEqual(appeal.status, SellerAppeal.Status.SUBMITTED)

    def test_owner_can_reinstate_after_fresh_checks_and_record_appeal_event(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Please reconsider the suspension.",
        )
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "appeal", "appeal_id": appeal.pk, "outcome": "reinstated",
            "reason": "Fresh review passed all verification requirements.",
            "evidence_reference": "CASE-REINSTATE-2",
            "identity_checked": "on", "business_checked": "on",
            "contact_checked": "on", "location_checked": "on",
        })
        self.assertRedirects(response, self.case_url)
        self.seller.refresh_from_db()
        appeal.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.VERIFIED)
        self.assertEqual(appeal.status, SellerAppeal.Status.REINSTATED)
        self.assertEqual(appeal.events.count(), 1)
        self.assertEqual(
            SellerVerificationEvent.objects.filter(
                seller=self.seller, new_status=SellerProfile.Status.VERIFIED
            ).count(), 1,
        )

    def test_appeal_can_enter_review_once_then_receive_final_outcome(self):
        appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Please reconsider the suspension.",
        )
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "appeal", "appeal_id": appeal.pk, "outcome": "in_review",
            "reason": "The case has been assigned for a detailed review.",
        })
        self.assertRedirects(response, self.case_url)
        appeal.refresh_from_db()
        self.assertEqual(appeal.status, SellerAppeal.Status.IN_REVIEW)
        self.assertIsNone(appeal.reviewed_at)
        self.assertEqual(appeal.events.count(), 1)

        repeated = self.client.post(self.url, {
            "action": "appeal", "appeal_id": appeal.pk, "outcome": "in_review",
            "reason": "Keep reviewing the case.",
        })
        self.assertRedirects(repeated, self.case_url)
        appeal.refresh_from_db()
        self.assertEqual(appeal.status, SellerAppeal.Status.IN_REVIEW)
        self.assertEqual(appeal.events.count(), 1)

        final = self.client.post(self.url, {
            "action": "appeal", "appeal_id": appeal.pk, "outcome": "upheld",
            "reason": "The original decision is supported by the evidence.",
        })
        self.assertRedirects(final, self.case_url)
        appeal.refresh_from_db()
        self.assertEqual(appeal.status, SellerAppeal.Status.UPHELD)
        self.assertIsNotNone(appeal.reviewed_at)
        self.assertEqual(appeal.events.count(), 2)

    def test_closed_appeal_cannot_be_decided_again(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Please reconsider the suspension.",
            status=SellerAppeal.Status.CLOSED,
        )
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {
            "action": "appeal", "appeal_id": appeal.pk, "outcome": "upheld",
            "reason": "Attempt to decide a closed appeal.",
        })
        self.assertRedirects(response, self.case_url)
        appeal.refresh_from_db()
        self.assertEqual(appeal.status, SellerAppeal.Status.CLOSED)
        self.assertEqual(appeal.events.count(), 0)

    def test_decision_endpoint_rejects_get(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url).status_code, 405)
