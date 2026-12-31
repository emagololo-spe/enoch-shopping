"""Shared ETG product and machine-capability registry.

The service catalogue remains the source of product identity and maturity.
Only explicitly listed capabilities are represented as callable integrations.
A product being listed here does not imply that its planned APIs are live.
"""
from storefront.etg_products import ETG_PRODUCTS


# This registry is intentionally an allowlist. Add a capability only after its
# owning product endpoint, permission checks and contract tests exist.
REGISTERED_CAPABILITIES = (
    {
        "name": "marketplace.catalogue.search",
        "product": "enock-shopping",
        "description": "Search active platform and verified-seller product listings.",
        "method": "POST",
        "path": "/ai/api/agent/invoke/",
        "input": {"action": "marketplace.catalogue.search", "query": "string (2-120 characters)"},
        "output": "Public product name, category, price, currency, seller display name and in-stock flag.",
        "risk": "read_only_public_data",
        "requires_user_confirmation": False,
        "enabled": True,
    },
)


def registered_capabilities():
    """Return defensive copies of the currently approved callable capabilities."""
    return [
        {**item, "input": dict(item["input"])}
        for item in REGISTERED_CAPABILITIES
    ]


def product_integration_registry():
    """Return all ETG products with only capabilities explicitly registered."""
    by_product = {}
    for capability in registered_capabilities():
        by_product.setdefault(capability["product"], []).append(capability)

    rows = []
    for product in ETG_PRODUCTS:
        rows.append({
            "slug": product["slug"],
            "name": product["name"],
            "division": product["division"],
            "status": product["status"],
            "status_label": product["status_label"],
            "capabilities": by_product.get(product["slug"], []),
        })
    return rows
