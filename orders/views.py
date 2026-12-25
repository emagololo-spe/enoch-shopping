from decimal import Decimal, InvalidOperation

from django.db import transaction
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Order, OrderItem
from .serializers import OrderSerializer
from catalog.models import Product
from shipping.models import Shipment, ShipmentEvent


class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related("items").order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["post"], url_path="checkout")
    @transaction.atomic
    def checkout(self, request):
        items = request.data.get("items")
        address = (request.data.get("shipping_address") or "").strip()
        country = (request.data.get("shipping_country") or "").strip()
        payment_method = (request.data.get("payment_method") or "cash_on_delivery").strip().lower()
        notes = (request.data.get("notes") or "").strip()

        if not isinstance(items, list) or not items:
            return Response({"detail": "Your cart must contain at least one item."}, status=400)
        if not address or not country:
            return Response({"detail": "Shipping address and country are required."}, status=400)
        if payment_method not in {"cash_on_delivery", "mtn_momo", "airtel_money", "card"}:
            return Response({"detail": "Unsupported payment method."}, status=400)

        currency = None
        subtotal = Decimal("0.00")
        prepared = []

        for raw in items:
            if not isinstance(raw, dict):
                return Response({"detail": "Each cart item must be an object."}, status=400)
            try:
                product_id = int(raw.get("product_id"))
                quantity = int(raw.get("quantity", 1))
            except (TypeError, ValueError):
                return Response({"detail": "Invalid cart item."}, status=400)

            if quantity < 1:
                return Response({"detail": "Quantity must be at least 1."}, status=400)

            try:
                product = Product.objects.select_for_update().select_related("seller").get(
                    pk=product_id,
                    status=Product.Status.ACTIVE,
                )
            except Product.DoesNotExist:
                return Response({"detail": f"Product {product_id} is unavailable."}, status=400)

            if product.stock_quantity < quantity:
                return Response({"detail": f"Not enough stock for {product.name}."}, status=400)
            if currency and product.currency != currency:
                return Response({"detail": "All checkout items must use the same currency."}, status=400)

            currency = product.currency
            subtotal += product.price * quantity
            prepared.append((product, quantity))

        # Shipping and tax are server-owned values. Until ETG has configured
        # server-side pricing rules, both remain zero; client-submitted amounts
        # are deliberately ignored.
        shipping_fee = Decimal("0.00")
        tax = Decimal("0.00")
        total = subtotal + shipping_fee + tax

        order = Order.objects.create(
            user=request.user,
            currency=currency or "UGX",
            subtotal=subtotal,
            shipping_fee=shipping_fee,
            tax=tax,
            total=total,
            shipping_address=address,
            shipping_country=country,
            payment_method=payment_method,
            notes=notes,
        )

        for product, quantity in prepared:
            OrderItem.objects.create(
                order=order,
                product=product,
                product_name=product.name,
                seller_name=product.seller.store_name if product.seller_id else "Enock Shopping Center",
                unit_price=product.price,
                quantity=quantity,
            )
            product.stock_quantity -= quantity
            product.save(update_fields=["stock_quantity", "updated_at"])

        shipment = Shipment.objects.create(
            order=order,
            carrier="Local Courier",
            status=Shipment.Status.PENDING,
            destination_address=address,
        )
        ShipmentEvent.objects.create(
            shipment=shipment,
            event_type=ShipmentEvent.EventType.CREATED,
            title="Order placed",
            description="Your order has been created and is waiting for pickup.",
            location=country,
        )

        return Response(OrderSerializer(order).data, status=201)

    @action(detail=True, methods=["post"], url_path="request-refund")
    def request_refund(self, request, pk=None):
        order = self.get_object()
        if order.status in [Order.Status.CANCELLED, Order.Status.REFUNDED]:
            return Response({"detail": "This order cannot be refunded."}, status=400)
        order.status = Order.Status.REFUND_REQUESTED
        order.notes = (order.notes + "\nRefund request: " + str(request.data.get("reason", ""))).strip()
        order.save(update_fields=["status", "notes", "updated_at"])
        return Response(OrderSerializer(order).data)
