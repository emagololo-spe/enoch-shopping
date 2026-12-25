from django.db.models import F, Sum
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from catalog.models import Product
from orders.models import Order, OrderItem

from .models import SellerProfile
from .permissions import SellerOwnerOrReadOnly
from .serializers import SellerProfileSerializer


class SellerProfileViewSet(viewsets.ModelViewSet):
    queryset = SellerProfile.objects.select_related("user").all().order_by("-created_at")
    serializer_class = SellerProfileSerializer
    permission_classes = [SellerOwnerOrReadOnly]

    def perform_create(self, serializer):
        if not self.request.user.is_authenticated:
            raise PermissionDenied("Authentication is required to create a seller profile.")
        if hasattr(self.request.user, "seller_profile"):
            raise PermissionDenied("You already have a seller profile.")
        # The serializer makes verification status and commission rate read-only.
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["get"], url_path="dashboard")
    def dashboard(self, request):
        if not request.user.is_authenticated:
            return Response({"detail": "Authentication required."}, status=401)
        try:
            seller = request.user.seller_profile
        except SellerProfile.DoesNotExist:
            return Response({"detail": "Create a seller profile first."}, status=400)

        products = Product.objects.filter(seller=seller)
        item_qs = OrderItem.objects.filter(product__seller=seller)
        order_ids = item_qs.values_list("order_id", flat=True).distinct()
        orders = Order.objects.filter(id__in=order_ids)

        # Gross merchandise value from paid/fulfilled orders only.
        # Multiply saved unit price by quantity; exclude pending, cancelled
        # and refunded orders from this seller revenue snapshot.
        revenue = item_qs.filter(
            order__status__in=[
                Order.Status.PAID,
                Order.Status.PROCESSING,
                Order.Status.SHIPPED,
                Order.Status.DELIVERED,
            ]
        ).aggregate(
            total=Sum(F("unit_price") * F("quantity"))
        )["total"] or 0
        return Response({
            "seller": SellerProfileSerializer(seller).data,
            "metrics": {
                "products": products.count(),
                "stock_units": products.aggregate(total=Sum("stock_quantity"))["total"] or 0,
                "orders": orders.count(),
                "revenue_snapshot": str(revenue),
            },
            "products": list(products.values(
                "id", "name", "price", "currency", "stock_quantity", "status"
            )[:50]),
        })
