from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from sellers.models import SellerProfile
from .models import Category, Product


User = get_user_model()


class VerifiedSellerCatalogueWriteTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Seller gate category", slug="seller-gate-category",
        )
        self.user = User.objects.create_user(
            username="seller-gate-user", password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Seller Gate Store",
            store_slug="seller-gate-store",
            status=SellerProfile.Status.PENDING,
        )
        self.payload = {
            "name": "Seller Gate Product",
            "slug": "seller-gate-product",
            "category": self.category.pk,
            "sku": "SELLER-GATE-001",
            "price": "25000.00",
            "stock_quantity": 3,
        }

    def test_pending_seller_cannot_create_catalogue_product(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/catalog/products/", self.payload, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Product.objects.filter(sku="SELLER-GATE-001").exists())

    def test_suspended_seller_cannot_create_catalogue_product(self):
        self.seller.status = SellerProfile.Status.SUSPENDED
        self.seller.save(update_fields=["status"])
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/catalog/products/", self.payload, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Product.objects.filter(sku="SELLER-GATE-001").exists())

    def test_verified_seller_can_submit_a_draft_listing(self):
        self.seller.status = SellerProfile.Status.VERIFIED
        self.seller.save(update_fields=["status"])
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/catalog/products/", self.payload, format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        product = Product.objects.get(sku="SELLER-GATE-001")
        self.assertEqual(product.seller, self.seller)
        self.assertEqual(product.status, Product.Status.DRAFT)

    def test_verified_seller_cannot_edit_another_sellers_listing(self):
        other = User.objects.create_user(
            username="other-seller-gate", email="other-seller-gate@example.test", password="test-password-123",
        )
        other_seller = SellerProfile.objects.create(
            user=other,
            store_name="Other Seller Gate Store",
            store_slug="other-seller-gate-store",
            status=SellerProfile.Status.VERIFIED,
        )
        product = Product.objects.create(
            name="Other Seller Listing",
            slug="other-seller-gate-listing",
            category=self.category,
            seller=other_seller,
            sku="OTHER-SELLER-GATE-001",
            price="10000.00",
            status=Product.Status.DRAFT,
        )
        self.seller.status = SellerProfile.Status.VERIFIED
        self.seller.save(update_fields=["status"])
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            f"/api/catalog/products/{product.pk}/",
            {"name": "Attempted takeover"},
            format="json",
        )
        self.assertIn(response.status_code, (403, 404))
        product.refresh_from_db()
        self.assertEqual(product.name, "Other Seller Listing")
