"""Validation policy for ETG integration requests.

This module validates proposed integration metadata only. It does not persist,
approve, activate, fetch, or execute an integration.
"""
import re
from urllib.parse import urlparse

from django.core.exceptions import ValidationError

from storefront.etg_products import ETG_PRODUCTS


PRODUCT_SLUGS = frozenset(item["slug"] for item in ETG_PRODUCTS)
CAPABILITY_RE = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+){1,5}$")
SCOPE_RE = re.compile(r"^[a-z][a-z0-9:_-]{1,79}$")

DATA_CLASSIFICATIONS = frozenset({
    "public",
    "internal",
    "confidential",
    "restricted",
})

RISK_FLAGS = frozenset({
    "money_movement",
    "payroll",
    "lending",
    "identity",
    "staff_access",
    "sensitive_personal_data",
    "external_webhook",
    "write_scope",
    "ai_tool",
})


def _required_text(payload, key, maximum):
    value = payload.get(key)
    if not isinstance(value, str):
        raise ValidationError({key: "Enter text."})
    value = value.strip()
    if not value:
        raise ValidationError({key: "This field is required."})
    if len(value) > maximum:
        raise ValidationError({key: f"Use no more than {maximum} characters."})
    return value


def validate_integration_request(payload):
    """Return normalized, bounded metadata or raise ValidationError.

    Only a documentation reference is accepted as a URL. It is never fetched.
    Provider secrets, tokens, credentials and full payout destinations are
    expressly rejected rather than stored in request metadata.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Request data must be an object.")

    allowed = {
        "product_slug", "capability_name", "purpose", "provider_name",
        "documentation_url", "data_classification", "requested_scopes",
        "risk_flags", "data_fields", "auth_summary", "audit_summary",
        "failure_summary", "test_evidence_summary",
    }
    unexpected = set(payload) - allowed
    if unexpected:
        raise ValidationError("Unsupported fields: " + ", ".join(sorted(unexpected)))

    product_slug = _required_text(payload, "product_slug", 80)
    if product_slug not in PRODUCT_SLUGS:
        raise ValidationError({"product_slug": "Select a registered ETG product."})

    capability_name = _required_text(payload, "capability_name", 120)
    if not CAPABILITY_RE.fullmatch(capability_name):
        raise ValidationError({"capability_name": "Use a namespaced capability identifier."})

    classification = _required_text(payload, "data_classification", 20)
    if classification not in DATA_CLASSIFICATIONS:
        raise ValidationError({"data_classification": "Choose a supported classification."})

    scopes = payload.get("requested_scopes", [])
    if not isinstance(scopes, list) or len(scopes) > 20:
        raise ValidationError({"requested_scopes": "Provide at most 20 scope names."})
    normalized_scopes = []
    for scope in scopes:
        if not isinstance(scope, str) or not SCOPE_RE.fullmatch(scope.strip()):
            raise ValidationError({"requested_scopes": "Each scope must be a valid short identifier."})
        normalized_scopes.append(scope.strip())
    if len(set(normalized_scopes)) != len(normalized_scopes):
        raise ValidationError({"requested_scopes": "Duplicate scopes are not allowed."})

    flags = payload.get("risk_flags", [])
    if not isinstance(flags, list) or len(flags) > len(RISK_FLAGS):
        raise ValidationError({"risk_flags": "Provide a valid list of risk flags."})
    if any(not isinstance(flag, str) or flag not in RISK_FLAGS for flag in flags):
        raise ValidationError({"risk_flags": "One or more risk flags are unsupported."})
    normalized_flags = sorted(set(flags))

    documentation_url = payload.get("documentation_url", "")
    if not isinstance(documentation_url, str) or len(documentation_url) > 500:
        raise ValidationError({"documentation_url": "Use a valid HTTPS documentation reference."})
    documentation_url = documentation_url.strip()
    if documentation_url:
        parsed = urlparse(documentation_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValidationError({"documentation_url": "Only public HTTPS documentation URLs are accepted."})

    return {
        "product_slug": product_slug,
        "capability_name": capability_name,
        "purpose": _required_text(payload, "purpose", 1000),
        "provider_name": _required_text(payload, "provider_name", 160),
        "documentation_url": documentation_url,
        "data_classification": classification,
        "requested_scopes": normalized_scopes,
        "risk_flags": normalized_flags,
        "data_fields": _required_text(payload, "data_fields", 1500),
        "auth_summary": _required_text(payload, "auth_summary", 1500),
        "audit_summary": _required_text(payload, "audit_summary", 1500),
        "failure_summary": _required_text(payload, "failure_summary", 1500),
        "test_evidence_summary": _required_text(payload, "test_evidence_summary", 1500),
        "requires_finance_compliance_review": bool(
            set(normalized_flags) & {
                "money_movement", "payroll", "lending", "identity",
                "sensitive_personal_data",
            }
        ),
        "requires_security_review": bool(
            set(normalized_flags) & {
                "external_webhook", "write_scope", "ai_tool",
                "money_movement", "payroll", "lending", "identity",
                "sensitive_personal_data",
            }
        ) or classification in {"confidential", "restricted"},
        "activation_allowed": False,
    }
