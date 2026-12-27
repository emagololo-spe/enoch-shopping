from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from sellers.models import SellerProfile

from .distance import DeliveryRoute
from .models import CustomerDeliveryLocation, DeliveryQuote, DeliveryTariff, ShippingZone


User = get_user_model()


class CustomerDeliveryQuoteApiTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="quote-customer", email="quote-customer@example.test",
            password="test-password-123",
        )
        self.other_customer = User.objects.create_user(
            username="quote-other", email="quote-other@example.test",
            password="test-password-123",
        )
        self.seller_user = User.objects.create_user(
            username="quote-seller", email="quote-seller@example.test",
            password="test-password-123",
        )
        self.verifier = User.objects.create_superuser(
            username="quote-verifier", email="quote-verifier@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Verified Quote Store",
            store_slug="verified-quote-store",
            status=SellerProfile.Status.VERIFIED,
            store_address="Store collection point, Kampala",
            store_latitude=Decimal("0.300000"),
            store_longitude=Decimal("32.500000"),
            store_location_verified=True,
            store_location_verified_at=timezone.now(),
            store_location_verified_by=self.verifier,
        )
        self.location = CustomerDeliveryLocation.objects.create(
            user=self.customer,
            label="Home",
            address="Customer address, Kampala",
            latitude=Decimal("0.400000"),
            longitude=Decimal("32.600000"),
            gps_consent=True,
        )
        self.zone = ShippingZone.objects.create(name="Uganda", country_codes=["UG"])
        self.tariff = DeliveryTariff.objects.create(
            name="Uganda quote test tariff",
            zone=self.zone,
            currency="UGX",
            base_fee=Decimal("1000.00"),
            rate_per_km=Decimal("500.00"),
            minimum_fee=Decimal("2000.00"),
            max_service_distance_km=Decimal("50.000"),
            active=True,
        )
        self.url = "/api/shipping/delivery-quotes/"
        self.client.force_authenticate(self.customer)

    @patch("shipping.quotes.get_road_route")
    def test_creates_quote_from_database_pins_and_server_tariff(self, route_lookup):
        route_lookup.return_value = DeliveryRoute(
            distance_km=Decimal("10.250"),
            duration_seconds=600,
            provider="osrm_compatible",
        )
        response = self.client.post(
            self.url,
            {
                "seller_id": self.seller.pk,
                "delivery_location_id": self.location.pk,
                "distance_km": "1",
                "delivery_fee": "1",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        quote = DeliveryQuote.objects.get()
        self.assertEqual(quote.distance_km, Decimal("10.250"))
        self.assertEqual(quote.fee, Decimal("6125"))
        self.assertEqual(quote.origin_latitude, self.seller.store_latitude)
        self.assertEqual(quote.destination_latitude, self.location.latitude)
        self.assertEqual(quote.base_fee_snapshot, Decimal("1000.00"))
        self.assertEqual(quote.rate_per_km_snapshot, Decimal("500.00"))
        self.assertEqual(quote.currency, "UGX")
        self.assertEqual(response.data["delivery_fee"], "6125")
        self.assertEqual(response.data["distance_km"], "10.250")
        route_lookup.assert_called_once_with(
            (self.seller.store_latitude, self.seller.store_longitude),
            (self.location.latitude, self.location.longitude),
        )

    @patch("shipping.quotes.get_road_route")
    def test_customer_cannot_quote_using_another_customers_pin(self, route_lookup):
        private_location = CustomerDeliveryLocation.objects.create(
            user=self.other_customer,
            label="Private",
            address="Private customer address",
            latitude=Decimal("0.410000"),
            longitude=Decimal("32.610000"),
            gps_consent=True,
        )
        response = self.client.post(
            self.url,
            {"seller_id": self.seller.pk, "delivery_location_id": private_location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        route_lookup.assert_not_called()
        self.assertEqual(DeliveryQuote.objects.count(), 0)

    @patch("shipping.quotes.get_road_route")
    def test_unverified_seller_location_cannot_be_used(self, route_lookup):
        self.seller.store_location_verified = False
        self.seller.store_location_verified_at = None
        self.seller.store_location_verified_by = None
        self.seller.save()
        response = self.client.post(
            self.url,
            {"seller_id": self.seller.pk, "delivery_location_id": self.location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        route_lookup.assert_not_called()

    @patch("shipping.quotes.get_road_route")
    def test_gps_pin_without_consent_cannot_be_used(self, route_lookup):
        manual_location = CustomerDeliveryLocation.objects.create(
            user=self.customer, label="Manual", address="Manual address, Kampala"
        )
        response = self.client.post(
            self.url,
            {"seller_id": self.seller.pk, "delivery_location_id": manual_location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        route_lookup.assert_not_called()

    @patch("shipping.quotes.get_road_route")
    def test_route_beyond_tariff_service_limit_is_rejected(self, route_lookup):
        route_lookup.return_value = DeliveryRoute(
            distance_km=Decimal("80.000"),
            duration_seconds=3600,
            provider="osrm_compatible",
        )
        response = self.client.post(
            self.url,
            {"seller_id": self.seller.pk, "delivery_location_id": self.location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(DeliveryQuote.objects.count(), 0)

    def test_missing_or_inactive_tariff_fails_closed(self):
        self.tariff.active = False
        self.tariff.save()
        with patch("shipping.quotes.get_road_route") as route_lookup:
            response = self.client.post(
                self.url,
                {"seller_id": self.seller.pk, "delivery_location_id": self.location.pk},
                format="json",
            )
        self.assertEqual(response.status_code, 400)
        route_lookup.assert_not_called()
        self.assertEqual(DeliveryQuote.objects.count(), 0)

    def test_quote_endpoint_requires_login(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            self.url,
            {"seller_id": self.seller.pk, "delivery_location_id": self.location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class DeliveryQuoteSnapshotImmutabilityTests(TestCase):
    def test_existing_quote_cannot_be_updated_or_deleted(self):
        customer = User.objects.create_user(username="quote-immutable-customer", email="quote-immutable-customer@example.test")
        seller_user = User.objects.create_user(username="quote-immutable-seller", email="quote-immutable-seller@example.test")
        verifier = User.objects.create_superuser(username="quote-immutable-verifier", email="quote-immutable-verifier@example.test")
        seller = SellerProfile.objects.create(
            user=seller_user,
            store_name="Immutable Quote Store",
            store_slug="immutable-quote-store",
            status=SellerProfile.Status.VERIFIED,
            store_address="Store",
            store_latitude=Decimal("0.3"),
            store_longitude=Decimal("32.5"),
            store_location_verified=True,
            store_location_verified_at=timezone.now(),
            store_location_verified_by=verifier,
        )
        location = CustomerDeliveryLocation.objects.create(
            user=customer, address="Home", latitude=Decimal("0.4"),
            longitude=Decimal("32.6"), gps_consent=True,
        )
        tariff = DeliveryTariff.objects.create(
            name="Immutable quote tariff", currency="UGX",
            max_service_distance_km=Decimal("10.000"), active=True,
        )
        from datetime import timedelta
        quote = DeliveryQuote.objects.create(
            customer=customer, seller=seller, delivery_location=location,
            tariff=tariff, origin_latitude=Decimal("0.3"), origin_longitude=Decimal("32.5"),
            destination_latitude=Decimal("0.4"), destination_longitude=Decimal("32.6"),
            distance_km=Decimal("2.000"), duration_seconds=120, currency="UGX",
            base_fee_snapshot=Decimal("0"), rate_per_km_snapshot=Decimal("0"),
            minimum_fee_snapshot=Decimal("0"), fee=Decimal("1000"), routing_provider="test",
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        quote.fee = Decimal("1")
        with self.assertRaisesMessage(ValueError, "immutable"):
            quote.save()
        with self.assertRaisesMessage(ValueError, "cannot be deleted"):
            quote.delete()
