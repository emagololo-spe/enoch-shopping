from types import SimpleNamespace
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from catalog.admin import ProductAdmin
from catalog.models import Category, Product
from sellers.admin import SellerProfileAdmin
from sellers.models import SellerProfile


User = get_user_model()


class SellerAgreementAdminPermissionTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.owner = User.objects.create_superuser(
            username="agreement-owner", email="owner@example.test",
            password="test-password-123",
        )
        self.generic_staff = User.objects.create_user(
            username="agreement-generic-staff", email="agreement-generic@example.test", is_staff=True,
            password="test-password-123",
        )
        self.shopping_supervisor = User.objects.create_user(
            username="agreement-shopping-supervisor", email="agreement-shopping@example.test", is_staff=True,
            password="test-password-123",
        )
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        self.shopping_supervisor.groups.add(group)
        self.model_admin = SellerProfileAdmin(SellerProfile, admin.site)

    def request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request

    def test_only_group_owner_can_see_commission_approval_actions(self):
        owner_actions = self.model_admin.get_actions(self.request(self.owner))
        supervisor_actions = self.model_admin.get_actions(self.request(self.shopping_supervisor))
        generic_actions = self.model_admin.get_actions(self.request(self.generic_staff))
        self.assertIn("approve_commission_agreement", owner_actions)
        self.assertIn("revoke_commission_agreement", owner_actions)
        self.assertNotIn("approve_commission_agreement", supervisor_actions)
        self.assertNotIn("revoke_commission_agreement", supervisor_actions)
        self.assertNotIn("approve_commission_agreement", generic_actions)

    def test_seller_profile_admin_is_scoped_to_shopping_roles(self):
        self.assertTrue(self.model_admin.has_view_permission(self.request(self.shopping_supervisor)))
        self.assertTrue(self.model_admin.has_change_permission(self.request(self.shopping_supervisor)))
        self.assertFalse(self.model_admin.has_view_permission(self.request(self.generic_staff)))
        self.assertTrue({
            "commission_rate", "commission_agreement_reference",
            "commission_agreement_approved",
        }.issubset(set(self.model_admin.get_readonly_fields(
            self.request(self.shopping_supervisor)
        ))))
        self.assertTrue(self.model_admin.has_delete_permission(self.request(self.owner)))
        self.assertFalse(self.model_admin.has_delete_permission(self.request(self.shopping_supervisor)))


class SellerProductPublicationAdminGateTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.owner = User.objects.create_superuser(
            username="publication-owner", email="publication-owner@example.test",
            password="test-password-123",
        )
        self.seller_user = User.objects.create_user(
            username="publication-seller", password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Publication Gate Store",
            store_slug="publication-gate-store",
            status=SellerProfile.Status.VERIFIED,
            commission_rate="5.00",
            commission_agreement_reference="SIGNED-AGREEMENT-001",
            commission_agreement_approved=False,
        )
        self.category = Category.objects.create(
            name="Publication Gate", slug="publication-gate",
        )
        self.product = Product.objects.create(
            name="Publication Gate Product",
            slug="publication-gate-product",
            category=self.category,
            seller=self.seller,
            sku="PUBLICATION-GATE-001",
            price="15000.00",
            status=Product.Status.DRAFT,
        )
        self.model_admin = ProductAdmin(Product, __import__("django").contrib.admin.site)
        self.request = self.factory.post("/admin/catalog/product/")
        self.request.user = self.owner

    def test_active_seller_product_is_not_saved_without_owner_approved_agreement(self):
        self.product.status = Product.Status.ACTIVE
        with patch.object(self.model_admin, "message_user") as notify:
            self.model_admin.save_model(
                self.request, self.product, SimpleNamespace(), change=True,
            )
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.DRAFT)
        notify.assert_called_once()

    def test_active_seller_product_requires_verified_seller(self):
        self.seller.status = SellerProfile.Status.PENDING
        self.seller.commission_agreement_approved = True
        self.seller.save(update_fields=["status", "commission_agreement_approved"])
        self.product.status = Product.Status.ACTIVE
        with patch.object(self.model_admin, "message_user") as notify:
            self.model_admin.save_model(
                self.request, self.product, SimpleNamespace(), change=True,
            )
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.DRAFT)
        notify.assert_called_once()

    def test_active_seller_product_can_publish_after_both_approval_gates(self):
        self.seller.commission_agreement_approved = True
        self.seller.save(update_fields=["commission_agreement_approved"])
        self.product.status = Product.Status.ACTIVE
        self.model_admin.save_model(
            self.request, self.product, SimpleNamespace(), change=True,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.ACTIVE)
