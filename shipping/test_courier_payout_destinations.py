from django.contrib.auth.models import Group
from rest_framework.test import APITestCase

from users.models import User
from users.access_control import division_group_name
from .models import DeliveryPartnerApplication, CourierPayoutDestination


class CourierPayoutDestinationTests(APITestCase):
    def setUp(self):
        self.courier = User.objects.create_user(
            username="approved-courier", email="approved-courier@example.test",
            password="Strong-test-pass-123",
        )
        DeliveryPartnerApplication.objects.create(
            user=self.courier, full_name="Approved Courier", phone="+256700000001",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        self.url = "/api/shipping/courier/payout-destination/"
        self.client.force_authenticate(self.courier)

    def test_approved_courier_can_register_masked_destination(self):
        response = self.client.put(self.url, {
            "method": "mobile_money", "provider_name": "Airtel Money",
            "masked_destination": "+256 7** *** 4321",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "pending")

    def test_unapproved_user_cannot_register_courier_destination(self):
        user = User.objects.create_user(username="unapproved-courier")
        self.client.force_authenticate(user)
        response = self.client.put(self.url, {
            "method": "bank", "provider_name": "Bank",
            "masked_destination": "Account ending 1234",
        }, format="json")
        self.assertEqual(response.status_code, 403)

    def test_finance_verification_and_change_invalidation(self):
        destination = CourierPayoutDestination.objects.create(
            user=self.courier, method="mobile_money", provider_name="Airtel Money",
            masked_destination="+256 7** *** 4321",
        )
        finance = User.objects.create_user(
            username="courier-finance", email="courier-finance@example.test",
            is_staff=True,
        )
        finance.groups.add(Group.objects.create(name=division_group_name("finance", "supervisor")))
        self.client.force_authenticate(finance)
        response = self.client.post(
            f"/api/admin/group-finance/payout-destinations/couriers/{self.courier.pk}/verify/",
            {
                "provider_recipient_reference": "airtel-recipient-token-123",
                "verification_evidence_reference": "COURIER-KYC-001",
            }, format="json",
        )
        self.assertEqual(response.status_code, 200)
        destination.refresh_from_db()
        self.assertEqual(destination.status, CourierPayoutDestination.Status.VERIFIED)

        self.client.force_authenticate(self.courier)
        response = self.client.put(self.url, {
            "method": "bank", "provider_name": "Example Bank",
            "masked_destination": "Account ending 8765",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        destination.refresh_from_db()
        self.assertEqual(destination.status, CourierPayoutDestination.Status.PENDING)
        self.assertFalse(destination.provider_recipient_reference)

    
    def test_courier_payout_verification_rejects_malformed_references(self):
        destination = CourierPayoutDestination.objects.create(
            user=self.courier, method="mobile_money", provider_name="Airtel Money",
            masked_destination="+256 7** *** 4321",
        )
        finance = User.objects.create_user(
            username="invalid-courier-finance", email="invalid-courier-finance@example.test", is_staff=True,
        )
        finance.groups.add(Group.objects.create(name=division_group_name("finance", "supervisor")))
        self.client.force_authenticate(finance)
        audit_before = __import__("group_finance.models", fromlist=["FinanceAuditEvent"]).FinanceAuditEvent.objects.count()
        invalid_values = [None, ["not", "text"], "", "R" * 181, "REF\\n001", "REF\\x7f001"]
        for reference in invalid_values:
            with self.subTest(reference=repr(reference)):
                response = self.client.post(
                    f"/api/admin/group-finance/payout-destinations/couriers/{self.courier.pk}/verify/",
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
