from rest_framework import status
from rest_framework.test import APITestCase


class ItemScopedReturnRequestTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem

        User = get_user_model()
        self.customer = User.objects.create_user(
            username="return-item-customer",
            email="return-item-customer@example.test",
            password="test-password-123",
        )
        self.order = Order.objects.create(
            user=self.customer,
            status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery",
            currency="UGX",
        )
        category = Category.objects.create(name="Return Goods", slug="return-goods")
        self.products = []
        self.items = []
        for index in (1, 2):
            product = Product.objects.create(
                name=f"Return product {index}",
                slug=f"return-product-{index}",
                category=category,
                sku=f"RETURN-ITEM-{index}",
                price="100.00",
                currency="UGX",
                stock_quantity=5,
                status=Product.Status.ACTIVE,
            )
            self.products.append(product)
            self.items.append(OrderItem.objects.create(
                order=self.order,
                product=product,
                product_name=product.name,
                unit_price="100.00",
                quantity=1,
            ))
        self.client.force_authenticate(self.customer)

    def submit(self, item, order=None):
        return self.client.post(
            "/api/shipping/returns/",
            {
                "order": order or self.order.pk,
                "order_item": item.pk if item else None,
                "reason": "The delivered item is damaged.",
            },
            format="json",
        )

    def test_customer_can_return_different_items_from_one_order(self):
        first = self.submit(self.items[0])
        second = self.submit(self.items[1])
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED, second.data)
        self.assertEqual(first.data["order_item"], self.items[0].pk)
        self.assertEqual(second.data["order_item"], self.items[1].pk)

    def test_duplicate_active_return_for_same_item_is_rejected(self):
        first = self.submit(self.items[0])
        duplicate = self.submit(self.items[0])
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("order_item", duplicate.data)

    def test_item_must_belong_to_selected_order(self):
        from orders.models import Order
        other_order = Order.objects.create(
            user=self.customer,
            status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery",
            currency="UGX",
        )
        response = self.submit(self.items[0], order=other_order.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("order_item", response.data)

    def test_legacy_whole_order_request_blocks_item_level_request(self):
        from shipping.models import ReturnRequest
        ReturnRequest.objects.create(
            order=self.order,
            user=self.customer,
            reason="Legacy whole-order return request.",
        )
        response = self.submit(self.items[0])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("order_item", response.data)

    def test_legacy_whole_order_request_without_item_remains_supported(self):
        response = self.submit(None)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsNone(response.data["order_item"])
