from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import CustomerDeliveryLocation


User = get_user_model()


class CustomerDeliveryLocationPrivacyTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="delivery-customer", email="delivery-customer@example.test",
            password="test-password-123",
        )
        self.other_customer = User.objects.create_user(
            username="other-delivery-customer", email="other-delivery@example.test",
            password="test-password-123",
        )
        self.url = "/api/shipping/delivery-locations/"
        self.client.force_authenticate(self.customer)

    def test_customer_can_save_manual_address_without_gps(self):
        response = self.client.post(
            self.url,
            {"label": "Home", "address": "Nabiganda, Butaleja, Uganda"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        location = CustomerDeliveryLocation.objects.get(user=self.customer)
        self.assertIsNone(location.latitude)
        self.assertFalse(location.gps_consent)
        self.assertIsNone(location.gps_consent_at)

    def test_gps_coordinates_require_explicit_consent(self):
        response = self.client.post(
            self.url,
            {
                "label": "Home",
                "address": "Nabiganda, Butaleja, Uganda",
                "latitude": "0.932100",
                "longitude": "33.950200",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(CustomerDeliveryLocation.objects.count(), 0)

    def test_customer_can_save_gps_pin_after_consent(self):
        response = self.client.post(
            self.url,
            {
                "label": "Home",
                "address": "Nabiganda, Butaleja, Uganda",
                "latitude": "0.932100",
                "longitude": "33.950200",
                "gps_consent": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        location = CustomerDeliveryLocation.objects.get(user=self.customer)
        self.assertTrue(location.gps_consent)
        self.assertIsNotNone(location.gps_consent_at)

    def test_customer_cannot_view_or_modify_another_customers_location(self):
        location = CustomerDeliveryLocation.objects.create(
            user=self.other_customer,
            label="Private",
            address="Private address",
        )
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        detail = self.client.patch(
            f"{self.url}{location.pk}/",
            {"address": "Attempted change"},
            format="json",
        )
        self.assertEqual(detail.status_code, 404)
        location.refresh_from_db()
        self.assertEqual(location.address, "Private address")

    def test_invalid_coordinates_are_rejected(self):
        response = self.client.post(
            self.url,
            {
                "address": "Nabiganda, Butaleja, Uganda",
                "latitude": "91",
                "longitude": "33",
                "gps_consent": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class CustomerDeliveryLocationModelValidationTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="delivery-model-customer",
            email="delivery-model-customer@example.test",
        )

    def test_direct_model_creation_normalizes_numeric_string_coordinates(self):
        from decimal import Decimal

        location = CustomerDeliveryLocation.objects.create(
            user=self.customer,
            address="Kampala",
            latitude="0.400000",
            longitude="32.600000",
            gps_consent=True,
        )
        location.refresh_from_db()
        self.assertEqual(location.latitude, Decimal("0.400000"))
        self.assertEqual(location.longitude, Decimal("32.600000"))
        self.assertIsNotNone(location.gps_consent_at)

    def test_direct_model_creation_rejects_non_finite_coordinates(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            CustomerDeliveryLocation.objects.create(
                user=self.customer,
                address="Kampala",
                latitude="NaN",
                longitude="32.600000",
                gps_consent=True,
            )
