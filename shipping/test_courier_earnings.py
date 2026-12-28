from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from orders.models import Order
from payments.models import Payment
from .courier_earnings import create_courier_earning_for_delivery
from .models import (
    CourierDispatchJob, CourierEarning, CourierEarningEvent, CourierEarningRate,
    DeliveryPartnerApplication, DeliveryProof, Shipment,
)


class CourierEarningAccrualTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="earning-customer", email="earning-customer@example.test",
            password="Strong-test-pass-123",
        )
        self.courier = User.objects.create_user(
            username="earning-courier", email="earning-courier@example.test",
            password="Strong-test-pass-123",
        )
        self.rate_creator = User.objects.create_user(username="rate-creator", email="rate-creator@example.test")
        self.rate_approver = User.objects.create_user(username="rate-approver", email="rate-approver@example.test")
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            payment_method="mtn_momo", currency="UGX",
            subtotal=Decimal("10000.00"), total=Decimal("10000.00"),
        )
        self.shipment = Shipment.objects.create(
            order=self.order, status=Shipment.Status.DELIVERED,
            actual_delivery_date=date.today(),
        )
        self.proof = DeliveryProof.objects.create(
            shipment=self.shipment, recipient_name="Customer",
            method=DeliveryProof.Method.RECIPIENT, recorded_by=self.rate_creator,
        )
        self.application = DeliveryPartnerApplication.objects.create(
            user=self.courier, full_name="Courier One", phone="+256700000001",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        self.job = CourierDispatchJob.objects.create(
            shipment=self.shipment, status=CourierDispatchJob.Status.ACCEPTED,
            opened_by=self.rate_creator, accepted_by=self.application,
            accepted_at=timezone.now(),
        )

    def make_rate(self):
        return CourierEarningRate.objects.create(
            transport_mode=CourierEarningRate.TransportMode.BICYCLE,
            currency="UGX", amount_per_delivery=Decimal("5000.00"),
            effective_from=date.today(), is_active=True,
            created_by=self.rate_creator, approved_by=self.rate_approver,
            approved_at=timezone.now(),
        )

    def confirm_payment(self):
        return Payment.objects.create(
            order=self.order, user=self.customer, provider="mtn_momo",
            reference="MTN-COURIER-EARNING-001",
            amount=Decimal("10000.00"), currency="UGX",
            status=Payment.Status.SUCCEEDED,
        )

    def test_verified_delivery_creates_one_finance_review_earning(self):
        self.make_rate()
        self.confirm_payment()

        earning = create_courier_earning_for_delivery(self.shipment.pk, actor=self.rate_creator)

        self.assertEqual(earning.courier_user, self.courier)
        self.assertEqual(earning.source_type, CourierEarning.SourceType.INDEPENDENT)
        self.assertEqual(earning.amount, Decimal("5000.00"))
        self.assertEqual(earning.currency, "UGX")
        self.assertEqual(earning.status, CourierEarning.Status.PENDING_REVIEW)
        self.assertEqual(earning.delivery_proof, self.proof)
        self.assertEqual(earning.events.count(), 1)

        repeated = create_courier_earning_for_delivery(self.shipment.pk, actor=self.rate_creator)
        self.assertEqual(repeated.pk, earning.pk)
        self.assertEqual(CourierEarning.objects.filter(shipment=self.shipment).count(), 1)

    def test_missing_payment_keeps_earning_on_hold(self):
        self.make_rate()

        earning = create_courier_earning_for_delivery(self.shipment.pk, actor=self.rate_creator)

        self.assertEqual(earning.status, CourierEarning.Status.ON_HOLD)
        self.assertIsNone(earning.payment_amount)
        self.assertIn("payment", earning.hold_reason.lower())

    def test_missing_approved_rate_keeps_earning_on_hold(self):
        self.confirm_payment()

        earning = create_courier_earning_for_delivery(self.shipment.pk, actor=self.rate_creator)

        self.assertEqual(earning.status, CourierEarning.Status.ON_HOLD)
        self.assertIsNone(earning.amount)
        self.assertIn("rate", earning.hold_reason.lower())

    def test_earning_cannot_be_created_without_delivery_proof(self):
        no_proof_order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            payment_method="mtn_momo", currency="UGX",
            subtotal=Decimal("10000.00"), total=Decimal("10000.00"),
        )
        no_proof_shipment = Shipment.objects.create(
            order=no_proof_order, status=Shipment.Status.DELIVERED,
            actual_delivery_date=date.today(),
        )
        other_courier = get_user_model().objects.create_user(username="earning-no-proof-courier", email="earning-no-proof-courier@example.test")
        other_application = DeliveryPartnerApplication.objects.create(
            user=other_courier, full_name="Courier Without Proof", phone="+256700000003",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        CourierDispatchJob.objects.create(
            shipment=no_proof_shipment, status=CourierDispatchJob.Status.ACCEPTED,
            opened_by=self.rate_creator, accepted_by=other_application,
            accepted_at=timezone.now(),
        )
        earning = create_courier_earning_for_delivery(no_proof_shipment.pk, actor=self.rate_creator)
        self.assertIsNone(earning)
        self.assertFalse(CourierEarning.objects.filter(shipment=no_proof_shipment).exists())

    def test_unapproved_courier_job_cannot_generate_earning(self):
        self.application.status = DeliveryPartnerApplication.Status.SUSPENDED
        self.application.save(update_fields=["status"])
        self.make_rate()
        self.confirm_payment()

        earning = create_courier_earning_for_delivery(self.shipment.pk, actor=self.rate_creator)

        self.assertIsNone(earning)
        self.assertFalse(CourierEarning.objects.filter(shipment=self.shipment).exists())

    def test_earning_snapshot_is_immutable(self):
        self.make_rate()
        self.confirm_payment()
        earning = create_courier_earning_for_delivery(self.shipment.pk, actor=self.rate_creator)
        earning.amount = Decimal("1.00")
        with self.assertRaises(Exception):
            earning.save()


class CourierEarningsPrivacyTests(APITestCase):
    def test_approved_courier_can_only_read_own_earnings(self):
        User = get_user_model()
        courier = User.objects.create_user(username="earnings-private-courier")
        DeliveryPartnerApplication.objects.create(
            user=courier, full_name="Courier Private", phone="+256700000002",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        self.client.force_authenticate(courier)
        response = self.client.get("/api/shipping/courier/earnings/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 0)
        self.assertIn("not proof", response.data["notice"])

    def test_unapproved_account_cannot_read_courier_earnings(self):
        User = get_user_model()
        user = User.objects.create_user(username="not-approved-earnings-viewer")
        self.client.force_authenticate(user)
        response = self.client.get("/api/shipping/courier/earnings/")
        self.assertEqual(response.status_code, 403)
