"""Read-only capabilities exposed to authorised ETG AI agents.

This is deliberately a narrow first gateway: discover capabilities and search
public marketplace listings. It cannot create orders, spend money, access private
customer/seller records, alter accounts, or initiate payouts.
"""
import re

from django.db.models import Q


GATEWAY_VERSION = "2026-12-30-v1"

CAPABILITIES = (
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


def discover_capabilities():
    """Return a copy so callers cannot mutate the module-level registry."""
    return [dict(item, input=dict(item["input"])) for item in CAPABILITIES]


def search_public_catalogue(query, limit=8):
    """Search only active products in active categories from platform/verified sellers."""
    from catalog.models import Product
    from sellers.models import SellerProfile

    cleaned = re.sub(r"\\s+", " ", str(query or "")).strip()
    if not 2 <= len(cleaned) <= 120:
        raise ValueError("Search query must contain 2–120 characters.")

    terms = re.findall(r"[a-zA-Z0-9]{2,40}", cleaned.lower())[:5]
    if not terms:
        return []

    matching = Q()
    for term in terms:
        matching |= (
            Q(name__icontains=term)
            | Q(description__icontains=term)
            | Q(category__name__icontains=term)
        )

    products = (
        Product.objects.select_related("category", "seller")
        .filter(
            matching,
            status=Product.Status.ACTIVE,
            category__is_active=True,
        )
        .filter(Q(seller__isnull=True) | Q(seller__status=SellerProfile.Status.VERIFIED))
        .order_by("-is_featured", "-created_at", "pk")[: min(max(int(limit), 1), 8)]
    )

    return [
        {
            "id": product.pk,
            "name": product.name,
            "description": re.sub(r"\\s+", " ", product.description or "").strip()[:240],
            "category": product.category.name,
            "price": str(product.price),
            "currency": product.currency,
            "seller": product.seller.store_name if product.seller_id else "Enock Shopping",
            "in_stock": product.stock_quantity > 0,
        }
        for product in products
    ]
