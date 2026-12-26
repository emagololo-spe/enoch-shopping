from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from catalog.models import Category, Product
from commissions.models import CommissionEntry
from orders.models import Order, OrderItem
from sellers.models import SellerProfile


class FinanceDashboardTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="group-finance-admin", email="group-finance@example.test",
            password="test-password",
        )
        self.customer = User.objects.create_user(
            username="finance-customer", email="finance-customer@example.test",
        )
        seller_user = User.objects.create_user(
            username="finance-seller", email="finance-seller@example.test",
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Finance Store", store_slug="finance-store",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Finance Goods", slug="finance-goods")
        product = Product.objects.create(
            name="Finance Item", slug="finance-item", category=category,
            seller=seller, sku="FINANCE-ITEM-001", price=Decimal("1000.00"),
            currency="UGX", stock_quantity=1,
        )
        order = Order.objects.create(
            user=self.customer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("1000.00"), total=Decimal("1000.00"),
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price=Decimal("1000.00"), quantity=1,
        )
        CommissionEntry.objects.create(
            order_item=item, seller=seller, buyer=self.customer,
            order_reference=f"ORDER-{order.pk}", currency="UGX",
            gross_amount=Decimal("1000.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("50.00"), seller_net_amount=Decimal("950.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="finance-entry-001",
            status=CommissionEntry.Status.APPROVED,
        )

    def test_finance_dashboard_is_staff_only(self):
        self.client.force_authenticate(self.customer)
        response = self.client.get("/api/admin/finance/")
        self.assertEqual(response.status_code, 403)

    def test_finance_dashboard_reports_ledger_values_by_currency(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/finance/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["currency_balances"] if item["currency"] == "UGX")
        self.assertEqual(row["gross_sales"], "1000.00")
        self.assertEqual(row["approved_platform_commission"], "50.00")
        self.assertEqual(row["approved_seller_earnings"], "950.00")
        self.assertEqual(row["available_seller_balance"], "950.00")
        self.assertIn("operational ledger summary", response.data["limitations"][0])
