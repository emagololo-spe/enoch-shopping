from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Commission
from .services import create_commission


class CommissionTests(TestCase):
    def setUp(self):
        self.seller = get_user_model().objects.create_user(
            username="seller", password="test-password-123"
        )

    def test_commission_and_seller_earnings_are_calculated(self):
        record = Commission.objects.create(
            seller=self.seller,
            order_reference="ORDER-001",
            order_amount=Decimal("100000"),
            commission_rate=Decimal("5.00"),
        )
        self.assertEqual(record.commission_amount, Decimal("5000.00"))
        self.assertEqual(record.seller_earnings, Decimal("95000.00"))

    def test_service_does_not_duplicate_same_seller_order(self):
        first, created_first = create_commission(
            seller=self.seller,
            order_reference="ORDER-002",
            order_amount="20000",
            commission_rate="3.25",
        )
        second, created_second = create_commission(
            seller=self.seller,
            order_reference="ORDER-002",
            order_amount="20000",
            commission_rate="3.25",
        )
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Commission.objects.filter(order_reference="ORDER-002").count(), 1)

    def test_commission_service_requires_explicit_agreed_rate(self):
        with self.assertRaises(TypeError):
            create_commission(
                seller=self.seller,
                order_reference="ORDER-003",
                order_amount="20000",
            )

    def test_zero_rate_is_supported_for_agreement_with_no_commission(self):
        record, created = create_commission(
            seller=self.seller,
            order_reference="ORDER-004",
            order_amount="20000",
            commission_rate="0",
        )

        self.assertTrue(created)
        self.assertEqual(record.commission_amount, Decimal("0.00"))
        self.assertEqual(record.seller_earnings, Decimal("20000.00"))
