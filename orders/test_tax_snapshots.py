from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APITestCase

from catalog.models import Category, Product
from orders.models import OrderTaxSnapshot


class OrderTaxSnapshotCheckoutTests(APITestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="tax-snapshot-buyer",
            email="tax-snapshot-buyer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user)
        category = Category.objects.create(name="Tax Snapshot", slug="tax-snapshot")
        self.product = Product.objects.create(
            name="Tax snapshot item",
            slug="tax-snapshot-item",
            category=category,
            sku="TAX-SNAPSHOT-001",
            price=Decimal("25000.00"),
            currency="UGX",
            stock_quantity=3,
            status=Product.Status.ACTIVE,
        )

    def test_checkout_records_honest_not_configured_tax_snapshot(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 2}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        snapshot = OrderTaxSnapshot.objects.get(order_id=response.data["id"])
        self.assertEqual(snapshot.status, OrderTaxSnapshot.Status.NOT_CONFIGURED)
        self.assertEqual(snapshot.jurisdiction_country, "Uganda")
        self.assertEqual(snapshot.currency, "UGX")
        self.assertEqual(snapshot.taxable_subtotal, Decimal("50000.00"))
        self.assertEqual(snapshot.taxable_shipping, Decimal("0.00"))
        self.assertEqual(snapshot.tax_amount, Decimal("0.00"))
        self.assertIn("not calculated", snapshot.assessment_note.lower())
        self.assertEqual(response.data["tax_snapshot"]["status"], "not_configured")

    def test_tax_snapshot_cannot_be_changed_or_deleted(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        snapshot = OrderTaxSnapshot.objects.get(order_id=response.data["id"])
        snapshot.tax_amount = Decimal("999.00")
        with self.assertRaises(ValidationError):
            snapshot.save()
        with self.assertRaises(ValidationError):
            snapshot.delete()
