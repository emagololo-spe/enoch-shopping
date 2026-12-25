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
