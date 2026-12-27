from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import DeliveryTariff, ShippingZone


class DeliveryTariffModelTests(TestCase):
    def test_owner_policy_can_store_a_ugx_distance_tariff(self):
        zone = ShippingZone.objects.create(name="Kampala", country_codes=["UG"])
        tariff = DeliveryTariff.objects.create(
            name="Kampala standard",
            zone=zone,
            currency="UGX",
            base_fee=Decimal("2000.00"),
            rate_per_km=Decimal("500.00"),
            minimum_fee=Decimal("3000.00"),
            max_service_distance_km=Decimal("40.000"),
            effective_from=date(2026, 12, 27),
        )
        self.assertEqual(tariff.currency, "UGX")
        self.assertFalse(tariff.active, "A newly created tariff must not become active implicitly.")

    def test_negative_pricing_is_rejected(self):
        tariff = DeliveryTariff(
            name="Invalid negative tariff",
            currency="UGX",
            base_fee=Decimal("-1.00"),
            max_service_distance_km=Decimal("10.000"),
        )
        with self.assertRaises(ValidationError):
            tariff.save()

    def test_invalid_currency_and_date_range_are_rejected(self):
        tariff = DeliveryTariff(
            name="Invalid date tariff",
            currency="ugx",
            max_service_distance_km=Decimal("10.000"),
            effective_from=date(2026, 12, 28),
            effective_until=date(2026, 12, 27),
        )
        with self.assertRaises(ValidationError):
            tariff.save()

    def test_zero_or_negative_service_distance_limit_is_rejected(self):
        tariff = DeliveryTariff(
            name="Invalid distance limit",
            currency="UGX",
            max_service_distance_km=Decimal("0.000"),
        )
        with self.assertRaises(ValidationError):
            tariff.save()
