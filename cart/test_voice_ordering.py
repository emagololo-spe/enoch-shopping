import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product
from cart.models import Cart, CartItem


class VoiceOrderingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="voice-customer", email="voice@example.test", password="test-password"
        )
        self.category = Category.objects.create(name="Groceries", slug="groceries", is_active=True)
        self.product = Product.objects.create(
            name="Rice 5kg", slug="rice-5kg", sku="VOICE-RICE-5KG",
            category=self.category, price="18000.00", currency="UGX",
            stock_quantity=10, status=Product.Status.ACTIVE,
        )
        self.client.force_login(self.user)

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    @patch("cart.voice_ordering.search_public_catalogue")
    def test_search_returns_public_catalogue_results_without_cart_mutation(self, search):
        search.return_value = [{
            "id": self.product.pk, "name": self.product.name, "price": "18000.00",
            "currency": "UGX", "category": "Groceries", "seller": "Enock Shopping",
            "in_stock": True,
        }]
        response = self.post_json(reverse("voice-catalogue-search"), {"query": "rice"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertFalse(Cart.objects.filter(user=self.user).exists())

    def test_add_to_cart_requires_explicit_customer_confirmation(self):
        response = self.post_json(reverse("voice-add-to-cart"), {
            "product_id": self.product.pk, "quantity": 1,
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Cart.objects.filter(user=self.user).exists())

    def test_confirmed_add_to_cart_only_changes_current_users_cart(self):
        response = self.post_json(reverse("voice-add-to-cart"), {
            "product_id": self.product.pk, "quantity": 2, "confirm_add_to_cart": True,
        })
        self.assertEqual(response.status_code, 200)
        item = CartItem.objects.get(cart__user=self.user, product=self.product)
        self.assertEqual(item.quantity, 2)
        self.assertEqual(response.json()["cart"]["items"][0]["product_name"], "Rice 5kg")

    def test_add_to_cart_rejects_quantity_above_available_stock(self):
        response = self.post_json(reverse("voice-add-to-cart"), {
            "product_id": self.product.pk, "quantity": 11, "confirm_add_to_cart": True,
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Cart.objects.filter(user=self.user).exists())

    def test_voice_ordering_page_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("voice-ordering-page"))
        self.assertEqual(response.status_code, 302)
