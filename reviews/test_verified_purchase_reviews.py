from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from catalog.models import Category, Product
from orders.models import Order, OrderItem
from payments.models import Payment
from reviews.models import Review


class VerifiedPurchaseReviewAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(username="review-customer", email="review-customer@example.test", password="Strong-Test-Password-123!")
        self.other_customer = User.objects.create_user(username="review-other", email="review-other@example.test", password="Strong-Test-Password-456!")
        self.category = Category.objects.create(name="Review Test Category", slug="review-test-category")
        self.product = Product.objects.create(
            name="Review Test Product", slug="review-test-product",
            description="A product used for review workflow tests.",
            category=self.category, sku="REVIEW-TEST-001",
            price="25000.00", currency="UGX", stock_quantity=5,
            status=Product.Status.ACTIVE,
        )

    def create_delivered_paid_order(self, user):
        order = Order.objects.create(
            user=user, status=Order.Status.DELIVERED, currency="UGX",
            subtotal="25000.00", total="25000.00",
        )
        OrderItem.objects.create(
            order=order, product=self.product, product_name=self.product.name,
            unit_price="25000.00", quantity=1,
        )
        Payment.objects.create(
            order=order, user=user, provider="test", reference=f"review-test-{user.pk}",
            amount="25000.00", currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        return order

    def test_cannot_review_without_delivered_paid_purchase_even_if_flag_is_spoofed(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/reviews/", {
            "product": self.product.pk, "rating": 5,
            "comment": "I bought this product and it was excellent.",
            "verified_purchase": True,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Review.objects.exists())

    def test_delivered_paid_customer_can_create_server_verified_review(self):
        self.create_delivered_paid_order(self.customer)
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/reviews/", {
            "product": self.product.pk, "rating": 5,
            "title": "Good product", "comment": "Delivered and payment confirmed.",
            "verified_purchase": False,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["verified_purchase"])
        self.assertEqual(Review.objects.get().user_id, self.customer.pk)

    def test_customer_cannot_edit_or_delete_another_customers_review(self):
        self.create_delivered_paid_order(self.customer)
        self.client.force_authenticate(self.customer)
        created = self.client.post("/api/reviews/", {
            "product": self.product.pk, "rating": 4, "comment": "A verified customer review.",
        }, format="json")
        self.assertEqual(created.status_code, 201, created.data)

        self.client.force_authenticate(self.other_customer)
        detail_url = f"/api/reviews/{created.data['id']}/"
        update = self.client.patch(detail_url, {"rating": 1}, format="json")
        delete = self.client.delete(detail_url)
        self.assertEqual(update.status_code, 403)
        self.assertEqual(delete.status_code, 403)
        self.assertTrue(Review.objects.filter(pk=created.data["id"]).exists())

    def test_customer_cannot_submit_more_than_one_review_for_same_product(self):
        self.create_delivered_paid_order(self.customer)
        self.client.force_authenticate(self.customer)
        payload = {"product": self.product.pk, "rating": 5, "comment": "First review."}
        first = self.client.post("/api/reviews/", payload, format="json")
        second = self.client.post("/api/reviews/", payload, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(Review.objects.filter(user=self.customer, product=self.product).count(), 1)
