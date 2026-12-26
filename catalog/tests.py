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


class ShoppingDivisionCatalogPermissionTests(APITestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        self.Group = Group
        self.division_group_name = division_group_name
        self.staff = User.objects.create_user(username="shopping-staff", is_staff=True)
        self.category = Category.objects.create(name="Shopping access", slug="shopping-access")
        self.pending = Product.objects.create(
            name="Pending listing", slug="pending-listing", category=self.category,
            sku="PENDING-LISTING-001", price="1000.00", status=Product.Status.PENDING,
        )
        self.active = Product.objects.create(
            name="Active listing", slug="active-listing", category=self.category,
            sku="ACTIVE-LISTING-001", price="2000.00", status=Product.Status.ACTIVE,
        )

    def grant(self, role):
        group, _ = self.Group.objects.get_or_create(
            name=self.division_group_name("shopping", role)
        )
        self.staff.groups.add(group)

    def test_unscoped_staff_can_browse_public_products_but_not_inactive_listings_or_write(self):
        self.client.force_authenticate(self.staff)
        public = self.client.get("/api/catalog/products/")
        self.assertEqual(public.status_code, 200)
        self.assertEqual([row["id"] for row in public.data["results"]], [self.active.pk])
        hidden = self.client.get("/api/catalog/products/?include_inactive=1")
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual([row["id"] for row in hidden.data["results"]], [self.active.pk])
        denied = self.client.post("/api/catalog/products/", {
            "name": "Unapproved staff listing", "slug": "unapproved-staff-listing",
            "category": self.category.pk, "sku": "UNAPPROVED-STAFF-001", "price": "500.00",
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_shopping_viewer_can_review_catalogue_but_cannot_write(self):
        self.grant("viewer")
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/catalog/products/?include_inactive=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.data["results"]}, {self.active.pk, self.pending.pk})
        denied = self.client.post("/api/catalog/categories/", {
            "name": "Viewer category", "slug": "viewer-category",
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_shopping_staff_can_create_listing_but_category_changes_need_supervisor(self):
        self.grant("staff")
        self.client.force_authenticate(self.staff)
        created = self.client.post("/api/catalog/products/", {
            "name": "ETG managed product", "slug": "etg-managed-product",
            "category": self.category.pk, "sku": "ETG-MANAGED-001", "price": "3500.00",
        }, format="json")
        self.assertEqual(created.status_code, 201)
        denied = self.client.post("/api/catalog/categories/", {
            "name": "Staff category", "slug": "staff-category",
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_shopping_supervisor_can_manage_categories(self):
        self.grant("supervisor")
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/catalog/categories/", {
            "name": "Supervisor category", "slug": "supervisor-category",
        }, format="json")
        self.assertEqual(response.status_code, 201)
