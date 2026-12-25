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
