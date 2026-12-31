from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from shipping.models import CourierPayoutDestination, DeliveryPartnerApplication


class CourierPayoutDestinationPrivacyTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.courier = User.objects.create_user(
            username="courier-destination-owner",
            email="courier-destination-owner@example.test",
            password="test-password",
        )
        self.application = DeliveryPartnerApplication.objects.create(
            user=self.courier,
            full_name="Approved Courier",
            phone="+256700000010",
            transport_mode=DeliveryPartnerApplication.TransportMode.MOTORCYCLE,
            service_area="Kampala",
            terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        self.url = "/api/shipping/courier/payout-destination/"
        self.client.force_authenticate(self.courier)

    def test_approved_courier_can_register_only_a_masked_destination(self):
        response = self.client.put(
            self.url,
            {
                "method": "mobile_money",
                "provider_name": "MTN MoMo",
                "masked_destination": "+256 7** *** 1234",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        destination = CourierPayoutDestination.objects.get(user=self.courier)
        self.assertEqual(destination.status, CourierPayoutDestination.Status.PENDING)
        self.assertFalse(destination.provider_recipient_reference)
        self.assertNotIn("provider_recipient_reference", response.data)
        self.assertNotIn("verified_by", response.data)

    def test_malformed_payout_destination_fields_are_rejected_without_writing(self):
        valid = {
            "method": "mobile_money",
            "provider_name": "MTN MoMo",
            "masked_destination": "ending 1234",
        }
        malformed_cases = [
            {"method": ["mobile_money"]},
            {"provider_name": ["MTN MoMo"]},
            {"masked_destination": None},
            {"provider_name": 123},
        ]
        for invalid in malformed_cases:
            with self.subTest(invalid=invalid):
                response = self.client.put(
                    self.url, {**valid, **invalid}, format="json"
                )
                self.assertEqual(response.status_code, 400)
                self.assertFalse(
                    CourierPayoutDestination.objects.filter(user=self.courier).exists()
                )

    def test_control_characters_in_provider_fields_are_rejected(self):
        for field, value in (
            ("provider_name", "MTN" + chr(10) + "MoMo"),
            ("masked_destination", "ending 1234" + chr(127)),
        ):
            with self.subTest(field=field):
                response = self.client.put(
                    self.url,
                    {
                        "method": "mobile_money",
                        "provider_name": "MTN MoMo",
                        "masked_destination": "ending 1234",
                        field: value,
                    },
                    format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertFalse(
                    CourierPayoutDestination.objects.filter(user=self.courier).exists()
                )

    def test_courier_cannot_submit_a_full_account_number(self):
        response = self.client.put(
            self.url,
            {
                "method": "mobile_money",
                "provider_name": "MTN MoMo",
                "masked_destination": "+256700000123",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CourierPayoutDestination.objects.filter(user=self.courier).exists())

    def test_courier_cannot_set_finance_verification_fields(self):
        response = self.client.put(
            self.url,
            {
                "method": "bank",
                "provider_name": "Example Bank",
                "masked_destination": "account ending 1234",
                "status": "verified",
                "provider_recipient_reference": "FORGED-RECIPIENT",
                "verification_evidence_reference": "FORGED-EVIDENCE",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CourierPayoutDestination.objects.filter(user=self.courier).exists())

    def test_destination_change_invalidates_finance_verification(self):
        verifier = get_user_model().objects.create_user(
            username="courier-destination-verifier",
            email="courier-destination-verifier@example.test",
        )
        CourierPayoutDestination.objects.create(
            user=self.courier,
            method=CourierPayoutDestination.Method.MOBILE_MONEY,
            provider_name="MTN MoMo",
            masked_destination="+256 7** *** 1234",
            provider_recipient_reference="PROVIDER-COURIER-RECIPIENT-1",
            status=CourierPayoutDestination.Status.VERIFIED,
            verification_evidence_reference="COURIER-DESTINATION-CHECK-1",
            verified_by=verifier,
            verified_at=timezone.now(),
        )
        response = self.client.put(
            self.url,
            {
                "method": "bank",
                "provider_name": "Example Bank",
                "masked_destination": "account ending 9876",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        destination = CourierPayoutDestination.objects.get(user=self.courier)
        self.assertEqual(destination.status, CourierPayoutDestination.Status.PENDING)
        self.assertFalse(destination.provider_recipient_reference)
        self.assertFalse(destination.verification_evidence_reference)
        self.assertIsNone(destination.verified_by_id)
        self.assertIsNone(destination.verified_at)

    def test_unapproved_user_cannot_register_or_read_courier_destination(self):
        self.application.status = DeliveryPartnerApplication.Status.PENDING
        self.application.save(update_fields=["status"])
        response = self.client.put(
            self.url,
            {
                "method": "mobile_money",
                "provider_name": "MTN MoMo",
                "masked_destination": "ending 1234",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_inactive_approved_courier_cannot_read_payout_destination(self):
        CourierPayoutDestination.objects.create(
            user=self.courier,
            method=CourierPayoutDestination.Method.MOBILE_MONEY,
            provider_name="MTN MoMo",
            masked_destination="ending 1234",
        )
        self.courier.is_active = False
        self.courier.save(update_fields=["is_active"])
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_destination_is_private_to_its_owner(self):
        other = get_user_model().objects.create_user(username="other-approved-courier")
        DeliveryPartnerApplication.objects.create(
            user=other,
            full_name="Other Courier",
            phone="+256700000011",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Kampala",
            terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        CourierPayoutDestination.objects.create(
            user=other,
            method=CourierPayoutDestination.Method.MOBILE_MONEY,
            provider_name="Airtel Money",
            masked_destination="ending 4321",
        )
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
