"""Customer-confirmed voice ordering endpoints for Enock Shopping.

Voice is only an input method. Search is read-only; adding an item to the
customer's own cart requires an explicit confirmation flag from the UI.
This module never creates an order, initiates payment, or changes delivery data.
"""
import json

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from django.views.decorators.http import require_POST

from catalog.models import Product
from sellers.models import SellerProfile
from .models import Cart, CartItem
from .serializers import CartSerializer
from ai_assistant.agent_gateway import search_public_catalogue
from ai_assistant.models import AgentGatewayAuditEvent
from users.throttles import AgentGatewayRateThrottle


def _payload(request):
    if len(request.body) > 4096:
        raise ValueError("Request is too large.")
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Send a valid JSON request.")
    if not isinstance(data, dict):
        raise ValueError("Send a JSON object.")
    return data


def _response(request, action, outcome, status_code, data, count=0):
    AgentGatewayAuditEvent.objects.create(
        actor=request.user,
        action=action,
        outcome=outcome,
        response_status=status_code,
        result_count=min(max(int(count), 0), 65535),
    )
    response = JsonResponse(data, status=status_code)
    return response


def _throttled(request):
    throttle = AgentGatewayRateThrottle()
    return not throttle.allow_request(request, None)


@login_required
@require_GET
def voice_ordering_page(request):
    return render(request, "cart/voice_ordering.html")


@login_required
@require_POST
def voice_catalogue_search(request):
    """Search active public listings; never mutate the cart."""
    if _throttled(request):
        return _response(request, "voice_order.search", AgentGatewayAuditEvent.Outcome.REJECTED,
                         429, {"error": "Please wait before searching again."})
    try:
        data = _payload(request)
        query = str(data.get("query", "")).strip()
        results = search_public_catalogue(query, limit=6)
    except ValueError as exc:
        return _response(request, "voice_order.search", AgentGatewayAuditEvent.Outcome.REJECTED,
                         400, {"error": str(exc)})
    return _response(request, "voice_order.search", AgentGatewayAuditEvent.Outcome.SUCCESS,
                     200, {"results": results, "read_only": True}, len(results))


@login_required
@require_POST
def voice_add_to_cart(request):
    """Add one explicitly confirmed product to the authenticated user's cart."""
    if _throttled(request):
        return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.REJECTED,
                         429, {"error": "Please wait before trying again."})
    try:
        data = _payload(request)
        if data.get("confirm_add_to_cart") is not True:
            return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.REJECTED,
                             400, {"error": "Review the item and explicitly confirm adding it to your cart."})
        product_id = int(data.get("product_id"))
        quantity = int(data.get("quantity", 1))
        if product_id < 1 or quantity < 1 or quantity > 99:
            raise ValueError("Choose a valid product and quantity from 1 to 99.")
    except (TypeError, ValueError) as exc:
        return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.REJECTED,
                         400, {"error": str(exc) or "Invalid product or quantity."})

    with transaction.atomic():
        product = (Product.objects.select_for_update()
                   .select_related("category", "seller")
                   .filter(pk=product_id, status=Product.Status.ACTIVE,
                           category__is_active=True).first())
        if not product or (product.seller_id and product.seller.status != SellerProfile.Status.VERIFIED):
            return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.REJECTED,
                             404, {"error": "That product is not currently available."})
        if quantity > product.stock_quantity:
            return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.REJECTED,
                             400, {"error": "There is not enough stock for that quantity."})

        cart, _ = Cart.objects.get_or_create(user=request.user)
        item, created = CartItem.objects.select_for_update().get_or_create(
            cart=cart, product=product, defaults={"quantity": quantity}
        )
        if not created:
            new_quantity = item.quantity + quantity
            if new_quantity > product.stock_quantity:
                return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.REJECTED,
                                 400, {"error": "The cart quantity would exceed available stock."})
            item.quantity = new_quantity
            item.save(update_fields=["quantity"])
        cart.refresh_from_db()
        payload = CartSerializer(cart).data

    return _response(request, "voice_order.cart_add", AgentGatewayAuditEvent.Outcome.SUCCESS,
                     200, {"cart": payload, "message": "Item added to your cart. Review your cart before checkout."},
                     len(payload.get("items", [])))
