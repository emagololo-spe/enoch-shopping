from django.contrib.auth.models import Group
from rest_framework.test import APITestCase

from users.models import User
from users.access_control import division_group_name
from .models import SellerProfile, SellerPayoutDestination


class SellerPayoutDestinationTests(APITestCase):
    def setUp(self):
        self.seller_user = User.objects.create_user(
            username="destination-seller", email="destination-seller@example.test",
            password="Strong-test-pass-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Destination Store",
            store_slug="destination-store", status=SellerProfile.Status.VERIFIED,
        )
        self.client.force_authenticate(self.seller_user)
        self.url = "/api/sellers/payout-destination/"

    def test_seller_can_register_only_a_masked_destination(self):
        response = self.client.put(self.url, {
            "method": "mobile_money", "provider_name": "MTN MoMo",
            "masked_destination": "+256 7** *** 1234",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "pending")
        self.assertFalse(SellerPayoutDestination.objects.get(seller=self.seller).provider_recipient_reference)

    def test_full_account_number_is_rejected(self):
        response = self.client.put(self.url, {
            "method": "mobile_money", "provider_name": "MTN MoMo",
            "masked_destination": "+256770123456",
        }, format="json")
        self.assertEqual(response.status_code, 400)

    def test_seller_cannot_set_finance_verification_fields(self):
        response = self.client.put(self.url, {
            "method": "bank", "provider_name": "Example Bank",
            "masked_destination": "Account ending 1234",
            "status": "verified",
            "provider_recipient_reference": "provider-token-123",
        }, format="json")
        self.assertEqual(response.status_code, 400)

    def test_payout_request_is_blocked_until_destination_is_verified(self):
        response = self.client.post(
            "/api/sellers/payouts/", {"amount": "10.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="destination-not-verified",
        )
        self.assertEqual(response.status_code, 409)

    def test_finance_verification_and_destination_change_invalidation(self):
        destination = SellerPayoutDestination.objects.create(
            seller=self.seller, method="mobile_money", provider_name="MTN MoMo",
            masked_destination="+256 7** *** 1234",
        )
        finance = User.objects.create_user(
            username="destination-finance", email="destination-finance@example.test",
            is_staff=True,
        )
        finance.groups.add(Group.objects.create(name=division_group_name("finance", "supervisor")))
        self.client.force_authenticate(finance)
        response = self.client.post(
            f"/api/admin/group-finance/payout-destinations/sellers/{self.seller.pk}/verify/",
            {
                "provider_recipient_reference": "momo-recipient-token-123",
                "verification_evidence_reference": "KYC-CHECK-001",
            }, format="json",
        )
        self.assertEqual(response.status_code, 200)
        destination.refresh_from_db()
        self.assertEqual(destination.status, SellerPayoutDestination.Status.VERIFIED)
        self.assertEqual(destination.verified_by, finance)

        self.client.force_authenticate(self.seller_user)
        response = self.client.put(self.url, {
            "method": "bank", "provider_name": "Example Bank",
            "masked_destination": "Account ending 9876",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        destination.refresh_from_db()
        self.assertEqual(destination.status, SellerPayoutDestination.Status.PENDING)
        self.assertEqual(destination.provider_recipient_reference, "")
        self.assertIsNone(destination.verified_by)

    
    def test_seller_payout_verification_rejects_malformed_references(self):
        destination = SellerPayoutDestination.objects.create(
            seller=self.seller, method="mobile_money", provider_name="MTN MoMo",
            masked_destination="+256 7** *** 1234",
        )
        finance = User.objects.create_user(
            username="invalid-seller-finance", email="invalid-seller-finance@example.test", is_staff=True,
        )
        finance.groups.add(Group.objects.create(name=division_group_name("finance", "supervisor")))
        self.client.force_authenticate(finance)
        audit_before = __import__("group_finance.models", fromlist=["FinanceAuditEvent"]).FinanceAuditEvent.objects.count()
        invalid_values = [None, ["not", "text"], "", "R" * 181, "REF\\n001", "REF\\x7f001"]
        for reference in invalid_values:
            with self.subTest(reference=repr(reference)):
                response = self.client.post(
                    f"/api/admin/group-finance/payout-destinations/sellers/{self.seller.pk}/verify/",
                    {
                        "provider_recipient_reference": reference,
                        "verification_evidence_reference": "EVIDENCE-001",
                    }, format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
                destination.refresh_from_db()
                self.assertEqual(destination.status, destination.Status.PENDING)
                self.assertFalse(destination.provider_recipient_reference)
        self.assertEqual(
            __import__("group_finance.models", fromlist=["FinanceAuditEvent"]).FinanceAuditEvent.objects.count(),
            audit_before,
        )
