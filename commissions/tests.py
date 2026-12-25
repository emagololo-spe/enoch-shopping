from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Commission, CommissionEntry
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


class OrderItemCommissionLedgerTests(TestCase):
    def setUp(self):
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile

        User = get_user_model()
        self.seller_user = User.objects.create_user(username="ledger-seller", email="ledger-seller@example.test")
        self.buyer = User.objects.create_user(username="ledger-buyer", email="ledger-buyer@example.test")
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Ledger Store",
            store_slug="ledger-store",
            status=SellerProfile.Status.VERIFIED,
            commission_rate=Decimal("7.50"),
            commission_agreement_approved=True,\n            commission_agreement_reference="AGREEMENT-LEDGER-001",
        )
        category = Category.objects.create(name="Ledger Category", slug="ledger-category")
        self.product = Product.objects.create(
            name="Ledger Product", slug="ledger-product", category=category,
            seller=self.seller, sku="LEDGER-001", price=Decimal("100.00"),
            currency="UGX", stock_quantity=10, status=Product.Status.ACTIVE,
        )
        self.order = Order.objects.create(
            user=self.buyer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("300.00"), total=Decimal("300.00"),
            payment_method="mtn_momo",
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            seller_name=self.seller.store_name, unit_price=Decimal("100.00"), quantity=3,
        )

    def test_paid_order_creates_quantity_based_commission_snapshot(self):
        from payments.models import Payment
        from .services import record_order_commissions
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        entries = record_order_commissions(
            order=self.order,
            eligibility_event="payment_confirmed",
        )
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry.gross_amount, Decimal("300.00"))
        self.assertEqual(entry.commission_rate, Decimal("7.50"))
        self.assertEqual(entry.commission_amount, Decimal("22.50"))
        self.assertEqual(entry.seller_net_amount, Decimal("277.50"))

    def test_recording_same_order_item_twice_is_idempotent(self):
        from payments.models import Payment
        from .services import record_order_commissions
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        first = record_order_commissions(order=self.order, eligibility_event="payment_confirmed")
        second = record_order_commissions(order=self.order, eligibility_event="payment_confirmed")
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertEqual(CommissionEntry.objects.count(), 1)

    def test_order_without_verified_payment_cannot_create_commission(self):
        from .services import record_order_commissions
        with self.assertRaises(ValueError):
            record_order_commissions(order=self.order, eligibility_event="payment_confirmed")
        self.assertEqual(CommissionEntry.objects.count(), 0)

    def test_seller_without_approved_agreement_is_skipped(self):
        from payments.models import Payment
        from .services import record_order_commissions
        self.seller.commission_agreement_approved = False
        self.seller.save(update_fields=["commission_agreement_approved"])
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        self.assertEqual(
            record_order_commissions(order=self.order, eligibility_event="payment_confirmed"),
            [],
        )

    def test_commission_snapshot_does_not_change_when_seller_rate_changes(self):
        from payments.models import Payment
        from .services import record_order_commissions
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        entry = record_order_commissions(order=self.order, eligibility_event="payment_confirmed")[0]
        self.seller.commission_rate = Decimal("12.00")
        self.seller.save(update_fields=["commission_rate"])
        entry.refresh_from_db()
        self.assertEqual(entry.commission_rate, Decimal("7.50"))
        self.assertEqual(entry.commission_amount, Decimal("22.50"))

    def test_platform_owned_product_never_creates_seller_commission(self):
        from catalog.models import Product
        from payments.models import Payment
        from .services import record_order_commissions
        platform_product = Product.objects.create(
            name="Platform Product", slug="platform-product",
            category=self.product.category, seller=None, sku="PLATFORM-001",
            price=Decimal("50.00"), currency="UGX", stock_quantity=2,
            status=Product.Status.ACTIVE,
        )
        from orders.models import OrderItem
        OrderItem.objects.create(
            order=self.order, product=platform_product, product_name=platform_product.name,
            seller_name="Enock Shopping Center", unit_price=Decimal("50.00"), quantity=1,
        )
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("350.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        entries = record_order_commissions(order=self.order, eligibility_event="payment_confirmed")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].order_item_id, self.item.pk)

    def test_commission_snapshot_fields_cannot_be_edited(self):
        from django.core.exceptions import ValidationError
        from payments.models import Payment
        from .services import record_order_commissions
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        entry = record_order_commissions(order=self.order, eligibility_event="payment_confirmed")[0]
        entry.commission_rate = Decimal("1.00")
        with self.assertRaises(ValidationError):
            entry.save()


    def test_cod_commission_requires_confirmed_delivery(self):
        from .services import record_order_commissions
        self.order.payment_method = "cash_on_delivery"
        self.order.status = self.order.Status.PENDING
        self.order.save(update_fields=["payment_method", "status"])
        with self.assertRaises(ValueError):
            record_order_commissions(order=self.order, eligibility_event="cod_delivered")
        self.order.status = self.order.Status.DELIVERED
        self.order.save(update_fields=["status"])
        entries = record_order_commissions(order=self.order, eligibility_event="cod_delivered")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].eligibility_event, "cod_delivered")
