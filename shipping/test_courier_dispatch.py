from django.contrib.auth import get_user_model
from django.db import IntegrityError
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient

from orders.models import Order
from .models import (
    CourierDispatchEvent, CourierDispatchJob, DeliveryPartnerApplication,
    Shipment,
)

User = get_user_model()


class IndependentCourierDispatchTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="dispatch-owner", email="dispatch-owner@example.test",
            password="Strong-test-pass-123",
        )
        self.customer = User.objects.create_user(
            username="dispatch-customer", email="dispatch-customer@example.test",
            password="Strong-test-pass-123",
        )
        self.courier = User.objects.create_user(
            username="independent-courier", email="independent-courier@example.test",
            password="Strong-test-pass-123",
        )
        self.other_courier = User.objects.create_user(
            username="other-independent-courier", email="other-independent-courier@example.test",
            password="Strong-test-pass-123",
        )
        self.application = DeliveryPartnerApplication.objects.create(
            user=self.courier, full_name="Independent Courier",
            phone="+256700000011", transport_mode="bicycle",
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
            reviewed_by=self.owner,
        )
        DeliveryPartnerApplication.objects.create(
            user=self.other_courier, full_name="Second Courier",
            phone="+256700000012", transport_mode="walking",
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
            reviewed_by=self.owner,
        )
        order = Order.objects.create(user=self.customer, status=Order.Status.PROCESSING)
        self.shipment = Shipment.objects.create(
            order=order, status=Shipment.Status.PROCESSING,
            origin_address="Seller collection point",
            origin_latitude=0.31, origin_longitude=32.58,
            destination_address="Customer delivery address",
            destination_latitude=0.32, destination_longitude=32.59,
        )
        self.client = APIClient()

    def test_only_logistics_supervisor_can_publish_and_job_is_audited(self):
        self.client.force_authenticate(self.courier)
        denied = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.owner)
        response = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        self.assertEqual(response.status_code, 201)
        job = CourierDispatchJob.objects.get(shipment=self.shipment)
        self.assertEqual(job.status, CourierDispatchJob.Status.OPEN)
        self.assertEqual(job.events.get().action, "opened")

    def test_publish_rejects_malformed_shipment_identifiers_without_server_error(self):
        self.client.force_authenticate(self.owner)
        for invalid in (None, "", 0, -1, True, [], {}, "not-a-number", "1.5"):
            with self.subTest(shipment_id=repr(invalid)):
                response = self.client.post(
                    "/api/shipping/courier/jobs/publish/",
                    {"shipment_id": invalid}, format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(CourierDispatchJob.objects.filter(shipment=self.shipment).exists())

    def test_inactive_staff_cannot_publish_courier_jobs(self):
        inactive_owner = User.objects.create_superuser(
            username="inactive-dispatch-owner",
            email="inactive-dispatch-owner@example.test",
            password="Strong-test-pass-123",
        )
        inactive_owner.is_active = False
        inactive_owner.save(update_fields=["is_active"])
        self.client.force_authenticate(inactive_owner)
        response = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(CourierDispatchJob.objects.filter(shipment=self.shipment).exists())

    def test_open_board_hides_exact_customer_and_seller_locations(self):
        self.client.force_authenticate(self.owner)
        self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        self.client.force_authenticate(self.courier)
        response = self.client.get("/api/shipping/courier/jobs/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["open_jobs"]), 1)
        serialized = str(response.data["open_jobs"])
        self.assertNotIn("Customer delivery address", serialized)
        self.assertNotIn("Seller collection point", serialized)
        self.assertNotIn("0.32", serialized)

    def test_first_approved_courier_accepts_and_only_the_assigned_courier_sees_private_locations(self):
        self.client.force_authenticate(self.owner)
        published = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        job_id = published.data["job_id"]

        self.client.force_authenticate(self.courier)
        accepted = self.client.post(f"/api/shipping/courier/jobs/{job_id}/accept/")
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["delivery"]["address"], "Customer delivery address")
        self.assertEqual(accepted.data["collection"]["address"], "Seller collection point")
        self.assertEqual(CourierDispatchEvent.objects.filter(job_id=job_id, action="accepted").count(), 1)

        self.client.force_authenticate(self.other_courier)
        rejected = self.client.post(f"/api/shipping/courier/jobs/{job_id}/accept/")
        self.assertEqual(rejected.status_code, 409)
        board = self.client.get("/api/shipping/courier/jobs/")
        self.assertEqual(board.data["my_active_jobs"], [])

    def test_acceptance_integrity_conflict_returns_409_without_breaking_request_transaction(self):
        self.client.force_authenticate(self.owner)
        published = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        job_id = published.data["job_id"]
        with patch.object(CourierDispatchJob, "save", side_effect=IntegrityError("simulated uniqueness race")):
            self.client.force_authenticate(self.courier)
            response = self.client.post(f"/api/shipping/courier/jobs/{job_id}/accept/")
        self.assertEqual(response.status_code, 409)
        job = CourierDispatchJob.objects.get(pk=job_id)
        self.assertEqual(job.status, CourierDispatchJob.Status.OPEN)
        self.assertIsNone(job.accepted_by_id)
        self.assertFalse(CourierDispatchEvent.objects.filter(job=job, action="accepted").exists())

    def test_courier_cannot_accept_a_second_active_job(self):
        self.client.force_authenticate(self.owner)
        first = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        second_order = Order.objects.create(user=self.customer, status=Order.Status.PROCESSING)
        second_shipment = Shipment.objects.create(order=second_order, status=Shipment.Status.PROCESSING)
        second = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": second_shipment.pk}, format="json",
        )
        self.client.force_authenticate(self.courier)
        self.assertEqual(self.client.post(f"/api/shipping/courier/jobs/{first.data['job_id']}/accept/").status_code, 200)
        blocked = self.client.post(f"/api/shipping/courier/jobs/{second.data['job_id']}/accept/")
        self.assertEqual(blocked.status_code, 409)

    def test_duplicate_job_for_one_shipment_is_rejected(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        ).status_code, 201)
        duplicate = self.client.post(
            "/api/shipping/courier/jobs/publish/",
            {"shipment_id": self.shipment.pk}, format="json",
        )
        self.assertEqual(duplicate.status_code, 409)
