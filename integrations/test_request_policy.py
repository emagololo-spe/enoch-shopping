from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from integrations.request_policy import validate_integration_request


class IntegrationRequestPolicyTests(SimpleTestCase):
    def payload(self, **overrides):
        data = {
            "product_slug": "enock-shopping",
            "capability_name": "marketplace.catalogue.lookup",
            "purpose": "Read the public catalogue for a connected ETG service.",
            "provider_name": "ETG internal service",
            "documentation_url": "https://example.org/docs",
            "data_classification": "public",
            "requested_scopes": ["catalogue:read"],
            "risk_flags": [],
            "data_fields": "Public product title and displayed price.",
            "auth_summary": "Authenticated session with server-side permission checks.",
            "audit_summary": "Record actor, request identifier and outcome only.",
            "failure_summary": "Fail closed on timeout; do not retry unknown writes.",
            "test_evidence_summary": "Contract tests required before release.",
        }
        data.update(overrides)
        return data

    def test_accepts_bounded_public_read_request_without_enabling_it(self):
        result = validate_integration_request(self.payload())
        self.assertEqual(result["product_slug"], "enock-shopping")
        self.assertFalse(result["requires_security_review"])
        self.assertFalse(result["requires_finance_compliance_review"])
        self.assertFalse(result["activation_allowed"])

    def test_money_movement_requires_security_and_finance_reviews(self):
        result = validate_integration_request(self.payload(
            risk_flags=["money_movement"],
            data_classification="restricted",
        ))
        self.assertTrue(result["requires_security_review"])
        self.assertTrue(result["requires_finance_compliance_review"])
        self.assertFalse(result["activation_allowed"])

    def test_unknown_product_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_integration_request(self.payload(product_slug="made-up-product"))

    def test_secret_like_unrecognised_fields_are_rejected(self):
        with self.assertRaises(ValidationError):
            validate_integration_request(self.payload(api_secret="never-store-this"))

    def test_non_https_documentation_reference_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_integration_request(self.payload(documentation_url="http://example.org/docs"))

    def test_duplicate_scopes_are_rejected(self):
        with self.assertRaises(ValidationError):
            validate_integration_request(self.payload(
                requested_scopes=["catalogue:read", "catalogue:read"],
            ))

    def test_unknown_risk_flag_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_integration_request(self.payload(risk_flags=["unrestricted_admin"]))

    def test_oversized_purpose_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_integration_request(self.payload(purpose="x" * 1001))
