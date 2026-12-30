from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APITestCase

from commissions.models import CommissionEntry, RefundAdjustment
from commissions.services import record_confirmed_refund
from catalog.models import Category, Product
from orders.models import Order, OrderItem
from sellers.models import SellerProfile


class RefundAdjustmentLedgerTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="refund-finance", email="refund-finance@example.test",
            password="test-password",
        )
        self.buyer = User.objects.create_user(
            username="refund-buyer", email="refund-buyer@example.test",
        )
        seller_user = User.objects.create_user(
            username="refund-seller", email="refund-seller@example.test",
        )
        self.seller = SellerProfile.objects.create(
            user=seller_user, store_name="Refund Store", store_slug="refund-store",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Refund Category", slug="refund-category")
        product = Product.objects.create(
            name="Refund Product", slug="refund-product", category=category,
            seller=self.seller, sku="REFUND-001", price=Decimal("1000.00"),
            currency="UGX", stock_quantity=1,
        )
        order = Order.objects.create(
            user=self.buyer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("1000.00"), total=Decimal("1000.00"),
            payment_method="mtn_momo",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=self.seller.store_name, unit_price=Decimal("1000.00"), quantity=1,
        )
        from group_finance.models import LedgerAccount, MarketplaceCommissionPostingMap
        from group_finance.services import post_marketplace_commission_entry
        clearing = LedgerAccount.objects.create(code="REFTEST-CLEAR", name="Refund test clearing", account_type="asset", normal_balance="debit")
        revenue = LedgerAccount.objects.create(code="REFTEST-REV", name="Refund test commission income", account_type="income", normal_balance="credit")
        payable = LedgerAccount.objects.create(code="REFTEST-PAY", name="Refund test seller payable", account_type="liability", normal_balance="credit")
        MarketplaceCommissionPostingMap.objects.create(
            clearing_asset_account=clearing, commission_income_account=revenue,
            seller_payable_account=payable,
        )
        self.entry = CommissionEntry.objects.create(
            order_item=item, seller=self.seller, buyer=self.buyer,
            order_reference=f"ORDER-{order.pk}", currency="UGX",
            gross_amount=Decimal("1000.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("50.00"), seller_net_amount=Decimal("950.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="refund-entry-001",
            status=CommissionEntry.Status.APPROVED,
        )
        post_marketplace_commission_entry(self.entry, self.staff)

    def record(self, amount, key, reference):
        return record_confirmed_refund(
            commission_entry_id=self.entry.pk,
            refunded_gross_amount=amount,
            refund_reference=reference,
            provider_reference=f"PROVIDER-{reference}",
            evidence_reference=f"EVIDENCE-{reference}",
            reason="Customer refund confirmed by payment provider",
            idempotency_key=key,
            processed_by=self.staff,
        )

    def test_partial_refund_reverses_commission_and_seller_net_proportionally(self):
        adjustment, created = self.record("250.00", "refund-key-1", "REF-001")
        self.assertTrue(created)
        self.assertEqual(adjustment.commission_reversal_amount, Decimal("12.50"))
        self.assertEqual(adjustment.seller_net_reversal_amount, Decimal("237.50"))
        self.assertEqual(adjustment.currency, "UGX")

    def test_multiple_partial_refunds_cannot_exceed_original_gross(self):
        self.record("250.00", "refund-key-2", "REF-002")
        self.record("750.00", "refund-key-3", "REF-003")
        with self.assertRaisesMessage(ValueError, "cannot exceed"):
            self.record("0.01", "refund-key-4", "REF-004")
        self.assertEqual(RefundAdjustment.objects.count(), 2)

    def test_idempotent_retry_returns_existing_adjustment(self):
        first, created_first = self.record("100.00", "refund-same-key", "REF-005")
        second, created_second = self.record("100.00", "refund-same-key", "REF-005")
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(RefundAdjustment.objects.count(), 1)

    def test_refund_adjustments_are_append_only(self):
        adjustment, _ = self.record("100.00", "refund-immutable", "REF-006")
        adjustment.reason = "Changed reason"
        with self.assertRaises(ValidationError):
            adjustment.save()
        with self.assertRaises(ValidationError):
            adjustment.delete()

    def test_confirmed_adjustment_is_linked_to_approved_customer_request(self):
        from orders.models import RefundRequest
        approver = get_user_model().objects.create_user(
            username="refund-finance-approver",
            email="refund-finance-approver@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        from django.utils import timezone
        refund_request = RefundRequest.objects.create(
            order_item=self.entry.order_item,
            customer=self.buyer,
            requested_amount=Decimal("100.00"),
            reason="Item arrived damaged",
            status=RefundRequest.Status.APPROVED,
            reviewed_by=approver,
            reviewed_at=timezone.now(),
        )
        adjustment, created = record_confirmed_refund(
            commission_entry_id=self.entry.pk,
            refunded_gross_amount="100.00",
            refund_reference="REF-LINKED",
            provider_reference="PROVIDER-LINKED",
            evidence_reference="EVIDENCE-LINKED",
            reason="Provider refund confirmed",
            idempotency_key="refund-linked-request",
            processed_by=self.staff,
            refund_request_id=refund_request.pk,
        )
        refund_request.refresh_from_db()
        self.assertTrue(created)
        self.assertEqual(adjustment.refund_request_id, refund_request.pk)
        self.assertEqual(refund_request.status, RefundRequest.Status.REFUNDED)

    def test_refund_requires_provider_and_evidence_references(self):
        with self.assertRaisesMessage(ValueError, "required"):
            record_confirmed_refund(
                commission_entry_id=self.entry.pk,
                refunded_gross_amount="10.00",
                refund_reference="REF-007", provider_reference="",
                evidence_reference="EVIDENCE-007", reason="Refund",
                idempotency_key="refund-no-provider", processed_by=self.staff,
            )


class RefundAdjustmentAPITests(APITestCase):
    def test_non_staff_cannot_record_refund_adjustment(self):
        user = get_user_model().objects.create_user(
            username="ordinary-refund-user", email="ordinary-refund@example.test",
        )
        self.client.force_authenticate(user)
        response = self.client.post(
            "/api/commissions/refund-adjustments/",
            {"commission_entry_id": 1, "refunded_gross_amount": "10.00"},
            format="json", HTTP_IDEMPOTENCY_KEY="not-staff",
        )
        self.assertEqual(response.status_code, 403)
