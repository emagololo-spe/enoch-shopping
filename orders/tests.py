from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from catalog.models import Category, Product
from orders.models import Order


User = get_user_model()


class MarketplaceCheckoutTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=self.user)
        category = Category.objects.create(name="Electronics", slug="electronics")
        self.product = Product.objects.create(
            name="Test phone",
            slug="test-phone",
            category=category,
            sku="TEST-PHONE-001",
            price="100000.00",
            currency="UGX",
            stock_quantity=5,
            status=Product.Status.ACTIVE,
        )

    def test_checkout_ignores_client_supplied_shipping_and_tax(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 2}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
                "shipping_fee": "-500000",
                "tax": "-200000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(str(order.subtotal), "200000.00")
        self.assertEqual(str(order.shipping_fee), "0.00")
        self.assertEqual(str(order.tax), "0.00")
        self.assertEqual(str(order.total), "200000.00")

    def test_platform_owned_product_can_be_checked_out(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.items.get().seller_name, "Enock Shopping Center")

    def test_checkout_rejects_unsupported_payment_method(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
                "payment_method": "unapproved-provider",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)


    def test_customer_cannot_edit_order_after_checkout(self):
        checkout = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(checkout.status_code, 201)
        order_id = checkout.data["id"]

        response = self.client.patch(
            reverse("orders-detail", kwargs={"pk": order_id}),
            {"shipping_address": "Changed address", "status": Order.Status.PAID},
            format="json",
        )
        self.assertEqual(response.status_code, 405)

        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.shipping_address, "Nabiganda")
        self.assertEqual(order.status, Order.Status.PENDING)


class MarketplaceCartTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="cartbuyer",
            email="cartbuyer@example.com",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=self.user)
        category = Category.objects.create(name="Home", slug="home")
        self.product = Product.objects.create(
            name="Test lamp",
            slug="test-lamp",
            category=category,
            sku="TEST-LAMP-001",
            price="25000.00",
            currency="UGX",
            stock_quantity=3,
            status=Product.Status.ACTIVE,
        )

    def test_active_product_can_be_added_to_cart(self):
        response = self.client.post(
            reverse("cart-add"),
            {"product_id": self.product.pk, "quantity": 2},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"][0]["quantity"], 2)

    def test_non_numeric_quantity_returns_validation_error(self):
        response = self.client.post(
            reverse("cart-add"),
            {"product_id": self.product.pk, "quantity": "two"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
