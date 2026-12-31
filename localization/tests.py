from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework.test import APITestCase
from rest_framework import status

from .models import Country, CountryMarketProfile, CurrencyRate, TaxRule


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

    def test_public_country_and_currency_rate_lookups_remain_available(self):
        self.assertEqual(self.client.get("/api/localization/countries/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/localization/rates/").status_code, status.HTTP_200_OK)

    def test_currency_conversion_uses_only_current_active_rates(self):
        from datetime import timedelta
        from django.utils import timezone

        now = timezone.now()
        CurrencyRate.objects.create(base="UGX", quote="USD", rate="0.00010000",
                                    effective_at=now - timedelta(days=1),
                                    expires_at=now - timedelta(seconds=1))
        CurrencyRate.objects.create(base="UGX", quote="USD", rate="0.00020000",
                                    effective_at=now + timedelta(days=1))
        CurrencyRate.objects.create(base="UGX", quote="USD", rate="0.00030000",
                                    effective_at=now - timedelta(hours=1), is_active=False)
        current = CurrencyRate.objects.create(
            base="UGX", quote="USD", rate="0.00040000",
            source=CurrencyRate.Source.MANUAL, source_reference="ETG treasury review",
            effective_at=now - timedelta(minutes=5),
        )
        response = self.client.get("/api/localization/rates/convert/",
                                   {"base": "UGX", "quote": "USD", "amount": "10000"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["rate"], str(current.rate))
        self.assertEqual(response.data["source"], "manual")
        self.assertEqual(response.data["source_reference"], "ETG treasury review")

    def test_currency_rate_rejects_invalid_pair_and_validity_window(self):
        with self.assertRaises(ValidationError):
            CurrencyRate.objects.create(base="US", quote="UGX", rate="1.2")
        with self.assertRaises(ValidationError):
            CurrencyRate.objects.create(base="UGX", quote="USD", rate="0")
        from datetime import timedelta
        from django.utils import timezone
        now = timezone.now()
        with self.assertRaises(ValidationError):
            CurrencyRate.objects.create(base="UGX", quote="USD", rate="1.2",
                                        effective_at=now,
                                        expires_at=now - timedelta(seconds=1))

    def test_currency_conversion_rejects_invalid_amounts(self):
        CurrencyRate.objects.create(base="UGX", quote="USD", rate="0.00027000")
        url = "/api/localization/rates/convert/"
        for amount in ("abc", "-10", "NaN", "Infinity", "0"):
            response = self.client.get(url, {"base": "UGX", "quote": "USD", "amount": amount})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, amount)


class TaxRuleGovernanceTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.creator = User.objects.create_user(username="tax-creator", email="tax-creator@example.test", password="test-password", is_staff=True)
        self.reviewer = User.objects.create_user(username="tax-reviewer", email="tax-reviewer@example.test", password="test-password", is_staff=True)
        self.country = Country.objects.create(code="UGA", name="Uganda", currency="UGX")
        self.url = "/api/localization/tax-rules/"

    def payload(self):
        return {
            "country": self.country.pk, "code": "VAT-STANDARD",
            "name": "Standard VAT (configured after legal review)", "tax_type": "vat",
            "rate": "0.0000", "is_inclusive": False, "applies_to_shipping": False,
            "effective_from": "2026-01-01", "source_reference": "Pending jurisdiction review",
            "evidence_reference": "ETG-LEGAL-REVIEW-001",
        }

    def test_tax_rules_are_staff_only(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_tax_rule_requires_independent_approval_and_is_immutable(self):
        self.client.force_authenticate(self.creator)
        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        rule_id = response.data["id"]
        self.assertEqual(response.data["status"], "draft")
        self.assertEqual(self.client.post(f"{self.url}{rule_id}/approve/").status_code, 400)
        self.client.force_authenticate(self.reviewer)
        approved = self.client.post(f"{self.url}{rule_id}/approve/")
        self.assertEqual(approved.status_code, 200, approved.data)
        rule = TaxRule.objects.get(pk=rule_id)
        self.assertEqual(rule.status, TaxRule.Status.APPROVED)
        rule.name = "Changed after approval"
        with self.assertRaises(ValidationError):
            rule.save()

    def test_tax_rate_and_period_validation(self):
        self.client.force_authenticate(self.creator)
        payload = self.payload()
        payload["rate"] = "101.0000"
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        payload = self.payload()
        payload["effective_until"] = "2025-12-31"
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
