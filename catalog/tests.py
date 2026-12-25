from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from sellers.models import SellerProfile

from .models import Category, Product
from .permissions import CatalogWritePermission
from .serializers import ProductSerializer


User = get_user_model()


class ProductSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="catalog-seller",
            email="catalog-seller@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Catalog Store",
            store_slug="catalog-store",
        )
        self.category = Category.objects.create(
            name="Electronics",
            slug="electronics",
        )

    def test_seller_cannot_set_product_owner_status_or_commission(self):
        serializer = ProductSerializer(data={
            "name": "Test Phone",
            "slug": "test-phone",
            "description": "Test product",
            "category": self.category.pk,
            "seller": None,
            "sku": "TEST-PHONE-001",
            "price": "100000.00",
            "currency": "UGX",
            "commission_rate": "0.00",
            "stock_quantity": 2,
            "status": Product.Status.ACTIVE,
            "is_featured": True,
        })
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("seller", serializer.validated_data)
        self.assertNotIn("status", serializer.validated_data)
        self.assertNotIn("commission_rate", serializer.validated_data)
        self.assertNotIn("is_featured", serializer.validated_data)

    def test_non_staff_cannot_edit_platform_owned_product(self):
        product = Product.objects.create(
            name="Platform Phone",
            slug="platform-phone",
            category=self.category,
            seller=None,
            sku="PLATFORM-PHONE-001",
            price="100000.00",
            stock_quantity=2,
            status=Product.Status.ACTIVE,
        )
        permission = CatalogWritePermission()
        request = type("Request", (), {"method": "PATCH", "user": self.user})()
        self.assertFalse(permission.has_object_permission(request, None, product))
