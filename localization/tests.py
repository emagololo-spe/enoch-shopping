from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from rest_framework import status
from django.core.exceptions import ValidationError

from .models import Country, CountryMarketProfile, CurrencyRate


class CountryMarketReadinessTests(APITestCase):
    def setUp(self):
        self.country = Country.objects.create(code="UGA", name="Uganda", currency="UGX", language="en", active=True)
        self.staff = get_user_model().objects.create_user(username="market-operator", password="test-password", is_staff=True)
        self.url = "/api/localization/market-profiles/"

    def test_market_profile_registry_is_staff_only(self):
        denied = self.client.get(self.url)
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.staff)
        created = self.client.post(self.url, {
            "country": self.country.pk, "stage": "planned",
            "supported_languages": ["en", "sw"], "supported_currencies": ["UGX"],
            "payment_methods": [], "shipping_methods": [],
        }, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertEqual(created.data["stage"], "planned")

    def test_market_cannot_go_live_without_verified_gates(self):
        with self.assertRaises(ValidationError):
            CountryMarketProfile.objects.create(
                country=self.country, stage=CountryMarketProfile.Stage.LIVE,
                supported_languages=["en"], supported_currencies=["UGX"],
                payment_methods=["manual"], terms_url="https://example.test/terms",
                privacy_notice_url="https://example.test/privacy", support_email="help@example.test",
            )

    def test_currency_conversion_rejects_invalid_amounts(self):
        CurrencyRate.objects.create(base="UGX", quote="USD", rate="0.00027000")
        url = "/api/localization/rates/convert/"
        for amount in ("abc", "-10", "NaN", "Infinity", "0"):
            response = self.client.get(url, {"base": "UGX", "quote": "USD", "amount": amount})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, amount)