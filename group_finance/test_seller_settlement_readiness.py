from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from catalog.models import Category, Product
from commissions.models import CommissionEntry, RefundAdjustment
from orders.models import Order, OrderItem
from sellers.models import SellerPayout, SellerPayoutDestination, SellerProfile


class SellerSettlementReadinessTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.finance_owner = User.objects.create_superuser(
            username="settlement-readiness-owner",
            email="settlement-readiness-owner@example.test",
            password="strong-test-password",
        )
        self.ordinary_user = User.objects.create_user(
            username="settlement-readiness-customer",
            email="settlement-readiness-customer@example.test",
            password="strong-test-password",
        )
        self.seller_user = User.objects.create_user(
            username="settlement-readiness-seller",
            email="settlement-readiness-seller@example.test",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Readiness Store",
            store_slug="readiness-store", status=SellerProfile.Status.VERIFIED,
        )
        self.category = Category.objects.create(
            name="Readiness Category", slug="readiness-category",
        )

    def test_report_calculates_delivered_earned_less_refunds_and_reservations(self):
        order = Order.objects.create(
            user=self.ordinary_user, status=Order.Status.DELIVERED,
            currency="UGX", subtotal=Decimal("1000.00"),
            total=Decimal("1000.00"),
        )
        product = Product.objects.create(
            name="Readiness Item", slug="readiness-item",
            category=self.category, seller=self.seller,
            sku="READINESS-001", price=Decimal("1000.00"),
            currency="UGX", stock_quantity=1,
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=self.seller.store_name,
            unit_price=Decimal("1000.00"), quantity=1,
        )
        entry = CommissionEntry.objects.create(
            order_item=item, seller=self.seller, buyer=self.ordinary_user,
            order_reference="READINESS-ORDER-1", currency="UGX",
            gross_amount=Decimal("1000.00"),
            commission_rate=Decimal("10.00"),
            commission_amount=Decimal("100.00"),
            seller_net_amount=Decimal("900.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="readiness-commission-1",
            status=CommissionEntry.Status.APPROVED,
        )
        RefundAdjustment.objects.create(
            commission_entry=entry, refund_reference="READINESS-REFUND-1",
            provider_reference="READINESS-PROVIDER-REFUND-1",
            evidence_reference="READINESS-REFUND-EVIDENCE",
            reason="Confirmed partial refund", currency="UGX",
            refunded_gross_amount=Decimal("200.00"),
            commission_reversal_amount=Decimal("20.00"),
            seller_net_reversal_amount=Decimal("180.00"),
            idempotency_key="readiness-refund-adjustment-1",
            processed_by=self.finance_owner,
        )
        SellerPayoutDestination.objects.create(
            seller=self.seller,
            method=SellerPayoutDestination.Method.MOBILE_MONEY,
            provider_name="MTN MoMo",
            masked_destination="******4321",
            status=SellerPayoutDestination.Status.PENDING,
        )
        SellerPayout.objects.create(
            seller=self.seller, amount=Decimal("100.00"), currency="UGX",
            status=SellerPayout.Status.PENDING,
            payout_method="mobile_money",
            destination_reference="******4321",
            idempotency_key="readiness-payout-pending",
        )
        SellerPayout.objects.create(
            seller=self.seller, amount=Decimal("50.00"), currency="UGX",
            status=SellerPayout.Status.CANCELLED,
            payout_method="mobile_money",
            destination_reference="******4321",
            idempotency_key="readiness-payout-cancelled",
        )

        self.client.force_authenticate(self.finance_owner)
        response = self.client.get(
            "/api/admin/group-finance/seller-settlement-readiness/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        row = next(
            result for result in response.data["results"]
            if result["seller_id"] == self.seller.pk
        )
        self.assertEqual(row["earned"], "900.00")
        self.assertEqual(row["refund_reversals"], "180.00")
        self.assertEqual(row["payouts_reserved_or_paid"], "100.00")
        self.assertEqual(row["available_for_payout_review"], "620.00")
        self.assertFalse(row["destination"]["verified"])
        self.assertNotIn("provider_recipient_reference", str(response.data))
        self.assertNotIn("READINESS-PROVIDER", str(response.data))

    def test_pending_order_commission_is_not_reported_as_delivered_payable(self):
        self.client.force_authenticate(self.finance_owner)
        response = self.client.get(
            "/api/admin/group-finance/seller-settlement-readiness/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["results"], [])
