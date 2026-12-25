from rest_framework import status
from rest_framework.test import APITestCase


class ShippingEndpointPermissionTests(APITestCase):
    def test_shipping_zones_remain_public_read_only_data(self):
        response = self.client.get("/api/shipping/zones/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_customer_shipments_require_authentication(self):
        response = self.client.get("/api/shipping/shipments/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_public_tracking_route_remains_available_without_login(self):
        response = self.client.get("/api/shipping/track/UNKNOWN-TRACKING-CODE/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["detail"], "Tracking number not found.")



class PublicTrackingPrivacyTests(APITestCase):
    def test_public_tracking_never_exposes_customer_address_or_precise_location(self):
        from datetime import date
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment, ShipmentLocation, ShipmentEvent

        customer = get_user_model().objects.create_user(username="tracking-customer")
        order = Order.objects.create(
            user=customer,
            shipping_address="Private Home Address, Kampala",
            shipping_country="Uganda",
        )
        shipment = Shipment.objects.create(
            order=order,
            tracking_number="ETG-PRIVACY-001",
            destination_address="Private Home Address, Kampala",
            destination_latitude=0.3476,
            destination_longitude=32.5825,
            current_latitude=0.3477,
            current_longitude=32.5826,
            estimated_delivery=date(2026, 12, 30),
        )
        ShipmentLocation.objects.create(
            shipment=shipment,
            latitude=0.3477,
            longitude=32.5826,
            address="Private delivery gate",
            status=Shipment.Status.IN_TRANSIT,
            status_note="Customer is waiting at the gate",
        )
        ShipmentEvent.objects.create(
            shipment=shipment,
            event_type=ShipmentEvent.EventType.ARRIVAL,
            title="Arrived at local hub",
            description="Courier called customer at private number",
            location="Private local address",
            latitude=0.3477,
            longitude=32.5826,
        )

        response = self.client.get("/api/shipping/track/ETG-PRIVACY-001/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], Shipment.Status.PENDING)
        self.assertNotIn("address", response.data)
        self.assertNotIn("current_latitude", response.data)
        self.assertNotIn("current_longitude", response.data)
        self.assertNotIn("destination_address", response.data)
        self.assertNotIn("destination_latitude", response.data)
        self.assertNotIn("destination_longitude", response.data)
        self.assertNotIn("locations", response.data)
        self.assertNotIn("description", response.data["events"][0])
        self.assertNotIn("location", response.data["events"][0])
        self.assertNotIn("latitude", response.data["events"][0])
        self.assertNotIn("longitude", response.data["events"][0])
        self.assertNotIn("Private Home Address", str(response.data))
        self.assertNotIn("Private delivery gate", str(response.data))


class ShipmentFulfilmentStateMachineTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment

        User = get_user_model()
        self.customer = User.objects.create_user(username="fulfilment-customer", email="fulfilment-customer@example.test")
        self.staff = User.objects.create_user(username="fulfilment-staff", email="fulfilment-staff@example.test", is_staff=True)
        self.order = Order.objects.create(
            user=self.customer,
            payment_method="cash_on_delivery",
            status=Order.Status.PENDING,
            shipping_address="Private customer address",
        )
        self.shipment = Shipment.objects.create(order=self.order)
        self.client.force_authenticate(self.staff)

    def transition(self, new_status):
        return self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/transition/",
            {"status": new_status, "note": "Operational handoff"},
            format="json",
        )

    def test_staff_must_follow_legal_fulfilment_transitions_and_order_syncs(self):
        from orders.models import Order
        from .models import Shipment, ShipmentEvent

        self.assertEqual(self.transition(Shipment.Status.PICKED_UP).status_code, 409)
        self.assertEqual(self.transition(Shipment.Status.PROCESSING).status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PROCESSING)

        self.assertEqual(self.transition(Shipment.Status.PICKED_UP).status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.SHIPPED)

        self.assertEqual(self.transition(Shipment.Status.IN_TRANSIT).status_code, 200)
        self.assertEqual(self.transition(Shipment.Status.OUT_FOR_DELIVERY).status_code, 200)
        response = self.transition(Shipment.Status.DELIVERED)
        self.assertEqual(response.status_code, 200)

        self.order.refresh_from_db()
        self.shipment.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERED)
        self.assertEqual(self.shipment.status, Shipment.Status.DELIVERED)
        self.assertIsNotNone(self.shipment.actual_delivery_date)
        self.assertEqual(
            self.shipment.events.filter(actor=self.staff).count(), 5
        )
        self.assertEqual(
            self.shipment.events.filter(
                event_type=ShipmentEvent.EventType.DELIVERED
            ).count(), 1
        )

    def test_customer_cannot_transition_shipment(self):
        from .models import Shipment

        self.client.force_authenticate(self.customer)
        response = self.transition(Shipment.Status.PROCESSING)
        self.assertEqual(response.status_code, 403)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_location_update_cannot_skip_fulfilment_transitions(self):
        from .models import Shipment

        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/update-location/",
            {
                "latitude": 0.3476,
                "longitude": 32.5825,
                "status": Shipment.Status.DELIVERED,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_cancelled_order_cannot_enter_fulfilment(self):
        from orders.models import Order
        from .models import Shipment

        self.order.status = Order.Status.CANCELLED
        self.order.save(update_fields=["status", "updated_at"])
        response = self.transition(Shipment.Status.PROCESSING)
        self.assertEqual(response.status_code, 409)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_unpaid_online_order_cannot_enter_fulfilment(self):
        from .models import Shipment

        self.order.payment_method = "mtn_momo"
        self.order.save(update_fields=["payment_method", "updated_at"])
        response = self.transition(Shipment.Status.PROCESSING)
        self.assertEqual(response.status_code, 409)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)
