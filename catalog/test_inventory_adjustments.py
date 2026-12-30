from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework.test import APITestCase

from catalog.models import Category, Product, StockMovement
from sellers.models import SellerProfile


User = get_user_model()


class SellerInventoryAdjustmentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="inventory-owner", email="inventory-owner@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user, store_name="Inventory Store",
            store_slug="inventory-store", status=SellerProfile.Status.VERIFIED,
        )
        self.other_user = User.objects.create_user(
            username="other-inventory-owner", email="other-inventory@example.test",
            password="test-password-123",
        )
        self.other_seller = SellerProfile.objects.create(
            user=self.other_user, store_name="Other Inventory Store",
            store_slug="other-inventory-store", status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Inventory Goods", slug="inventory-goods")
        self.product = Product.objects.create(
            name="Inventory Item", slug="inventory-item", category=category,
            seller=self.seller, sku="INVENTORY-001", price="10000.00",
            stock_quantity=8, status=Product.Status.ACTIVE,
        )
        self.other_product = Product.objects.create(
            name="Other Inventory Item", slug="other-inventory-item",
            category=category, seller=self.other_seller,
            sku="INVENTORY-002", price="12000.00", stock_quantity=3,
            status=Product.Status.ACTIVE,
        )
        self.url = f"/api/catalog/products/{self.product.pk}/inventory/"
        self.client.force_authenticate(self.user)

    def _adjust(self, delta, key=None, reason="Supplier stock count"):
        return self.client.post(
            self.url, {"quantity_delta": delta, "reason": reason},
            format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid4()),
        )

    def test_seller_adjusts_own_stock_and_creates_audit_movement(self):
        response = self._adjust(5)
        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 13)
        movement = StockMovement.objects.get(product=self.product)
        self.assertEqual((movement.quantity_before, movement.quantity_after), (8, 13))
        self.assertEqual(movement.actor, self.user)

    def test_seller_cannot_adjust_another_sellers_product(self):
        response = self.client.post(
            f"/api/catalog/products/{self.other_product.pk}/inventory/",
            {"quantity_delta": 2, "reason": "Supplier stock count"},
            format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )
        self.assertEqual(response.status_code, 404)
        self.other_product.refresh_from_db()
        self.assertEqual(self.other_product.stock_quantity, 3)

    def test_platform_owned_product_is_not_seller_adjustable(self):
        self.product.seller = None
        self.product.save(update_fields=["seller"])
        response = self._adjust(1)
        self.assertEqual(response.status_code, 404)

    def test_adjustment_cannot_make_available_stock_negative(self):
        response = self._adjust(-9)
        self.assertEqual(response.status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertFalse(StockMovement.objects.filter(product=self.product).exists())

    def test_invalid_delta_and_reason_are_rejected(self):
        for delta in (0, -1.5, "two", True, 100001):
            with self.subTest(delta=delta):
                response = self._adjust(delta)
                self.assertEqual(response.status_code, 400)
        response = self._adjust(1, reason="bad")
        self.assertEqual(response.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)

    def test_idempotent_retry_does_not_apply_adjustment_twice(self):
        key = uuid4()
        first = self._adjust(4, key=key)
        second = self._adjust(4, key=key)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 12)
        self.assertEqual(StockMovement.objects.filter(product=self.product).count(), 1)

    def test_reused_idempotency_key_with_different_payload_is_rejected(self):
        key = uuid4()
        self.assertEqual(self._adjust(2, key=key).status_code, 201)
        response = self._adjust(3, key=key)
        self.assertEqual(response.status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 10)

    def test_stock_movement_cannot_be_updated_or_deleted(self):
        self._adjust(1)
        movement = StockMovement.objects.get(product=self.product)
        movement.reason = "Altered history"
        with self.assertRaises(ValidationError):
            movement.save()
        with self.assertRaises(ValidationError):
            movement.delete()

    def test_unverified_seller_is_denied(self):
        self.seller.status = SellerProfile.Status.PENDING
        self.seller.save()
        response = self._adjust(1)
        self.assertEqual(response.status_code, 403)

    def test_low_stock_notification_is_sent_only_when_crossing_threshold(self):
        from notifications.models import Notification
        self.product.stock_quantity = 7
        self.product.save(update_fields=["stock_quantity"])
        first = self._adjust(-2, reason="Physical stock count")
        self.assertEqual(first.status_code, 201)
        notice = Notification.objects.filter(
            user=self.user, kind="inventory", related_type="product",
            related_id=self.product.pk,
        )
        self.assertEqual(notice.count(), 1)
        self.assertIn("5 available", notice.first().message)

        second = self._adjust(-1, reason="Damaged item removed")
        self.assertEqual(second.status_code, 201)
        self.assertEqual(notice.count(), 1)

    def test_seller_can_configure_low_stock_threshold_for_own_product(self):
        response = self.client.post(self.url, {"low_stock_threshold": 12}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.low_stock_threshold, 12)
        readback = self.client.get(self.url)
        self.assertEqual(readback.data["low_stock_threshold"], 12)
        self.assertTrue(readback.data["is_low_stock"])

    def test_seller_cannot_change_another_sellers_threshold(self):
        response = self.client.post(
            f"/api/catalog/products/{self.other_product.pk}/inventory/",
            {"low_stock_threshold": 20},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.other_product.refresh_from_db()
        self.assertEqual(self.other_product.low_stock_threshold, 5)

    def test_invalid_low_stock_threshold_is_rejected(self):
        for threshold in (-1, 100001, 1.5, True, "ten"):
            with self.subTest(threshold=threshold):
                response = self.client.post(
                    self.url, {"low_stock_threshold": threshold}, format="json"
                )
                self.assertEqual(response.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.low_stock_threshold, 5)

    def test_low_stock_notification_uses_configured_threshold(self):
        from notifications.models import Notification
        self.product.stock_quantity = 12
        self.product.save(update_fields=["stock_quantity"])
        response = self.client.post(self.url, {"low_stock_threshold": 10}, format="json")
        self.assertEqual(response.status_code, 200)
        adjusted = self._adjust(-2, reason="Physical stock count")
        self.assertEqual(adjusted.status_code, 201, adjusted.data)
        notice = Notification.objects.filter(
            user=self.user, kind="inventory", related_id=self.product.pk
        )
        self.assertEqual(notice.count(), 1)
        self.assertIn("10 available", notice.first().message)

    def test_adjustment_below_exceptional_threshold_applies_immediately(self):
        response = self._adjust(49, reason="Verified stock count")
        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 57)
        self.assertTrue(StockMovement.objects.filter(product=self.product, quantity_delta=49).exists())

    def test_large_adjustment_retry_returns_same_pending_request(self):
        key = uuid4()
        first = self._adjust(50, key=key, reason="Large supplier delivery")
        second = self._adjust(50, key=key, reason="Large supplier delivery")
        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.data["request_id"], second.data["request_id"])
        from catalog.models import InventoryAdjustmentRequest
        self.assertEqual(InventoryAdjustmentRequest.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)

    def test_large_adjustment_waits_for_supervisor_approval(self):
        from catalog.models import InventoryAdjustmentRequest
        response = self._adjust(50, reason="Large supplier delivery")
        self.assertEqual(response.status_code, 202, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)
        request_row = InventoryAdjustmentRequest.objects.get()
        self.assertEqual(request_row.status, InventoryAdjustmentRequest.Status.PENDING)
        self.assertFalse(StockMovement.objects.filter(product=self.product).exists())

    def _shopping_supervisor(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        supervisor = User.objects.create_user(
            username="shopping-supervisor", email="shopping-supervisor@example.test",
            password="test-password-123", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        supervisor.groups.add(group)
        return supervisor

    def test_supervisor_page_lists_pending_request_details(self):
        from django.urls import reverse
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        self._adjust(50, reason="Large supplier delivery")
        supervisor = User.objects.create_user(
            username="inventory-page-supervisor",
            email="inventory-page-supervisor@example.test",
            password="test-password-123",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        supervisor.groups.add(group)
        self.client.force_authenticate(user=None)
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:staff_inventory_approval_center"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Inventory Item")
        self.assertContains(response, "Large supplier delivery")
        self.assertContains(response, "Inventory Store")

    def test_shopping_supervisor_can_approve_large_adjustment(self):
        from catalog.models import InventoryAdjustmentRequest
        self._adjust(50, reason="Large supplier delivery")
        request_row = InventoryAdjustmentRequest.objects.get()
        supervisor = self._shopping_supervisor()
        self.client.force_authenticate(supervisor)
        response = self.client.post(
            f"/api/catalog/inventory/adjustment-requests/{request_row.pk}/review/",
            {"decision": "approve", "review_note": "Supplier delivery checked"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        request_row.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 58)
        self.assertEqual(request_row.status, InventoryAdjustmentRequest.Status.APPROVED)
        movement = StockMovement.objects.get(product=self.product)
        self.assertEqual(movement.quantity_delta, 50)
        self.assertEqual(movement.actor, self.user)
        from django.urls import reverse
        self.client.force_login(supervisor)
        page = self.client.get(reverse("storefront:staff_inventory_approval_center"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Recent approval history")
        self.assertContains(page, "Supplier delivery checked")
        self.assertContains(page, "Approved")

    def test_generic_staff_cannot_review_inventory_requests(self):
        from catalog.models import InventoryAdjustmentRequest
        self._adjust(50, reason="Large supplier delivery")
        request_row = InventoryAdjustmentRequest.objects.get()
        generic_staff = User.objects.create_user(
            username="generic-staff", email="generic-staff@example.test",
            password="test-password-123", is_staff=True,
        )
        self.client.force_authenticate(generic_staff)
        response = self.client.get("/api/catalog/inventory/adjustment-requests/")
        self.assertEqual(response.status_code, 403)

    def test_reviewer_cannot_approve_own_adjustment_request(self):
        from catalog.models import InventoryAdjustmentRequest
        self._adjust(50, reason="Large supplier delivery")
        request_row = InventoryAdjustmentRequest.objects.get()
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        group, _ = Group.objects.get_or_create(name=division_group_name("shopping", "supervisor"))
        self.user.groups.add(group)
        response = self.client.post(
            f"/api/catalog/inventory/adjustment-requests/{request_row.pk}/review/",
            {"decision": "approve", "review_note": "I approve my own request"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)

    def test_rejected_large_adjustment_does_not_change_stock(self):
        from catalog.models import InventoryAdjustmentRequest
        self._adjust(50, reason="Large supplier delivery")
        request_row = InventoryAdjustmentRequest.objects.get()
        self.client.force_authenticate(self._shopping_supervisor())
        response = self.client.post(
            f"/api/catalog/inventory/adjustment-requests/{request_row.pk}/review/",
            {"decision": "reject", "review_note": "Count evidence is insufficient"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        request_row.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(request_row.status, InventoryAdjustmentRequest.Status.REJECTED)
        self.assertFalse(StockMovement.objects.filter(product=self.product).exists())

    def test_inventory_history_is_limited_to_own_product(self):
        self._adjust(2)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["available_stock"], 10)
        self.assertEqual(len(response.data["movements"]), 1)
        self.assertNotIn("other_product", response.data)


class SellerInventoryCountTests(SellerInventoryAdjustmentTests):
    def _count(self, quantity, key=None, reason="Physical shelf count verified"):
        return self.client.post(
            f"{self.url}count/",
            {"counted_available_quantity": quantity, "reason": reason},
            format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid4()),
        )

    def test_seller_submits_count_snapshot_without_changing_stock(self):
        from catalog.models import InventoryCountSubmission
        response = self._count(6)
        self.assertEqual(response.status_code, 202, response.data)
        self.product.refresh_from_db()
        row = InventoryCountSubmission.objects.get()
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual((row.system_available_quantity, row.counted_available_quantity, row.variance), (8, 6, -2))

    def test_seller_cannot_count_another_sellers_product(self):
        response = self.client.post(
            f"/api/catalog/products/{self.other_product.pk}/inventory/count/",
            {"counted_available_quantity": 4, "reason": "Physical shelf count verified"},
            format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )
        self.assertEqual(response.status_code, 404)

    def test_duplicate_pending_count_is_blocked(self):
        self.assertEqual(self._count(7).status_code, 202)
        response = self._count(6)
        self.assertEqual(response.status_code, 409)

    def test_count_idempotency_retry_returns_original_submission(self):
        key = uuid4()
        first = self._count(6, key=key, reason="Shelf count verified")
        retry = self._count(6, key=key, reason="Shelf count verified")
        self.assertEqual(first.status_code, 202, first.data)
        self.assertEqual(retry.status_code, 202, retry.data)
        self.assertEqual(first.data["count_id"], retry.data["count_id"])
        from catalog.models import InventoryCountSubmission
        self.assertEqual(InventoryCountSubmission.objects.count(), 1)

    def test_count_idempotency_key_reuse_with_different_evidence_is_rejected(self):
        key = uuid4()
        first = self._count(6, key=key, reason="Shelf count verified")
        conflict = self._count(5, key=key, reason="Different count evidence")
        self.assertEqual(first.status_code, 202, first.data)
        self.assertEqual(conflict.status_code, 409)
        from catalog.models import InventoryCountSubmission
        self.assertEqual(InventoryCountSubmission.objects.count(), 1)

    def test_supervisor_approval_posts_variance_to_stock_ledger(self):
        from catalog.models import InventoryCountSubmission
        self._count(6)
        row = InventoryCountSubmission.objects.get()
        self.client.force_authenticate(self._shopping_supervisor())
        response = self.client.post(
            f"/api/catalog/inventory/count-submissions/{row.pk}/review/",
            {"decision": "approve", "review_note": "Evidence checked and count confirmed"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        row.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 6)
        self.assertEqual(row.status, InventoryCountSubmission.Status.APPROVED)
        movement = StockMovement.objects.get(product=self.product)
        self.assertEqual((movement.quantity_delta, movement.quantity_before, movement.quantity_after), (-2, 8, 6))

    def test_stale_count_cannot_overwrite_stock_changed_after_submission(self):
        from catalog.models import InventoryCountSubmission
        self._count(6)
        row = InventoryCountSubmission.objects.get()
        self.product.stock_quantity = 10
        self.product.save(update_fields=["stock_quantity", "updated_at"])
        self.client.force_authenticate(self._shopping_supervisor())
        response = self.client.post(
            f"/api/catalog/inventory/count-submissions/{row.pk}/review/",
            {"decision": "approve", "review_note": "Count evidence checked"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        row.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 10)
        self.assertEqual(row.status, InventoryCountSubmission.Status.STALE)
        self.assertFalse(StockMovement.objects.filter(product=self.product).exists())

    def test_supervisor_page_lists_pending_physical_count_details(self):
        from django.urls import reverse
        self._count(6, reason="Shelf count and photo evidence checked")
        supervisor = self._shopping_supervisor()
        self.client.force_authenticate(user=None)
        self.client.force_login(supervisor)
        response = self.client.get(reverse("storefront:staff_inventory_approval_center"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Physical stock count submissions")
        self.assertContains(response, "Shelf count and photo evidence checked")
        self.assertContains(response, "Physical count decisions")
