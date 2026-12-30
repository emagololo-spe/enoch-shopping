from django.db.models import Q
from rest_framework import permissions, viewsets
from rest_framework.exceptions import ValidationError

from catalog.models import Product
from orders.models import Order, OrderItem
from payments.models import Payment

from .models import Review
from .serializers import ReviewSerializer


class ReviewPermission(permissions.BasePermission):
    """Anyone may read public reviews; only the author may change their own."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.is_authenticated and obj.user_id == request.user.id


class ReviewViewSet(viewsets.ModelViewSet):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, ReviewPermission]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]

    def get_queryset(self):
        # Do not expose reviews for unpublished or inactive products.
        return Review.objects.select_related("user", "product").filter(
            product__status=Product.Status.ACTIVE
        ).order_by("-created_at")

    def perform_create(self, serializer):
        product = serializer.validated_data["product"]
        if product.status != Product.Status.ACTIVE:
            raise ValidationError({"product": "Reviews are available only for active products."})

        # A review is verified only after a delivered order and authenticated
        # payment confirmation. A payment prompt or COD declaration is not proof.
        eligible = OrderItem.objects.filter(
            product=product,
            order__user=self.request.user,
            order__status=Order.Status.DELIVERED,
            order__payment__status=Payment.Status.SUCCEEDED,
        ).exists()
        if not eligible:
            raise ValidationError({
                "product": "A verified review is available after this product has been delivered and its payment confirmed."
            })
        serializer.save(user=self.request.user, verified_purchase=True)
