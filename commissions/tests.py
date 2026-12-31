from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APITestCase

from .models import Commission, CommissionEntry
from .services import create_commission
from users.access_control import division_group_name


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
            commission_agreement_approved=True,
            commission_agreement_reference="AGREEMENT-LEDGER-001",
        )
        category = Category.objects.create(name="Ledger Category", slug="ledger-category")
        self.product = Product.objects.create(
            name="Ledger Product", slug="ledger-product", category=category,
            seller=self.seller, sku="LEDGER-001", price=Decimal("100.00"),
            currency="UGX", stock_quantity=10, status=Product.Status.ACTIVE,
        )
        from group_finance.models import LedgerAccount, MarketplaceCommissionPostingMap
        clearing = LedgerAccount.objects.create(code="MKT-CLEAR", name="Marketplace clearing", account_type="asset", normal_balance="debit")
        revenue = LedgerAccount.objects.create(code="MKT-REV", name="Marketplace commission revenue", account_type="income", normal_balance="credit")
        payable = LedgerAccount.objects.create(code="MKT-PAY", name="Seller payable", account_type="liability", normal_balance="credit")
        MarketplaceCommissionPostingMap.objects.create(
            clearing_asset_account=clearing, commission_income_account=revenue,
            seller_payable_account=payable,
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
            order=self.order, eligibility_event="payment_confirmed", actor=self.buyer,
        )
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry.gross_amount, Decimal("300.00"))
        self.assertEqual(entry.commission_rate, Decimal("7.50"))
        self.assertEqual(entry.commission_amount, Decimal("22.50"))
        self.assertEqual(entry.seller_net_amount, Decimal("277.50"))
        from group_finance.models import JournalEntry, JournalLine
        journal = JournalEntry.objects.get(reference=f"AUTO-MARKETPLACE-COMMISSION-{entry.pk}")
        self.assertEqual(journal.status, JournalEntry.Status.POSTED)
        lines = list(JournalLine.objects.filter(journal=journal).select_related("account"))
        self.assertEqual(len(lines), 3)
        self.assertEqual(sum((line.debit for line in lines)), Decimal("300.00"))
        self.assertEqual(sum((line.credit for line in lines)), Decimal("300.00"))
        self.assertEqual(next(line.credit for line in lines if line.account.account_type == "liability"), Decimal("277.50"))
        self.assertEqual(next(line.credit for line in lines if line.account.account_type == "income"), Decimal("22.50"))

    def test_recording_same_order_item_twice_is_idempotent(self):
        from payments.models import Payment
        from .services import record_order_commissions
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        first = record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer)
        second = record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer)
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertEqual(CommissionEntry.objects.count(), 1)
        from group_finance.models import JournalEntry
        self.assertEqual(JournalEntry.objects.filter(reference__startswith="AUTO-MARKETPLACE-COMMISSION-").count(), 1)

    def test_order_without_verified_payment_cannot_create_commission(self):
        from .services import record_order_commissions
        with self.assertRaises(ValueError):
            record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer)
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
            record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer),
            [],
        )

    def test_commission_snapshot_does_not_change_when_seller_rate_changes(self):
        from payments.models import Payment
        from .services import record_order_commissions
        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount=Decimal("300.00"), currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        entry = record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer)[0]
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
        entries = record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer)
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
        entry = record_order_commissions(order=self.order, eligibility_event="payment_confirmed", actor=self.buyer)[0]
        entry.commission_rate = Decimal("1.00")
        with self.assertRaises(ValidationError):
            entry.save()


    def test_cod_commission_requires_confirmed_delivery(self):
        from .services import record_order_commissions
        self.order.payment_method = "cash_on_delivery"
        self.order.status = self.order.Status.PENDING
        self.order.save(update_fields=["payment_method", "status"])
        with self.assertRaises(ValueError):
            record_order_commissions(order=self.order, eligibility_event="cod_delivered", actor=self.buyer)
        self.order.status = self.order.Status.DELIVERED
        self.order.save(update_fields=["status"])
        entries = record_order_commissions(order=self.order, eligibility_event="cod_delivered", actor=self.buyer)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].eligibility_event, "cod_delivered")


class CommissionEntryAPITests(APITestCase):
    def setUp(self):
        from catalog.models import Category, Product
        from commissions.models import CommissionEntry
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile

        User = get_user_model()
        self.seller_user = User.objects.create_user(
            username="statement-seller", email="statement-seller@example.test"
        )
        other_user = User.objects.create_user(
            username="other-statement-seller", email="other-statement-seller@example.test"
        )
        buyer = User.objects.create_user(
            username="statement-buyer", email="statement-buyer@example.test"
        )
        seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Statement Store",
            store_slug="statement-store",
        )
        other_seller = SellerProfile.objects.create(
            user=other_user, store_name="Other Statement Store",
            store_slug="other-statement-store",
        )
        category = Category.objects.create(name="Statement Category", slug="statement-category")
        product = Product.objects.create(
            name="Statement Product", slug="statement-product", category=category,
            seller=seller, sku="STATEMENT-001", price=Decimal("100.00"),
            currency="UGX", stock_quantity=2, status=Product.Status.ACTIVE,
        )
        other_product = Product.objects.create(
            name="Other Statement Product", slug="other-statement-product", category=category,
            seller=other_seller, sku="STATEMENT-002", price=Decimal("200.00"),
            currency="UGX", stock_quantity=2, status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=buyer, status=Order.Status.PAID, currency="UGX",
            subtotal=Decimal("300.00"), total=Decimal("300.00"),
            payment_method="mtn_momo",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price=Decimal("100.00"), quantity=1,
        )
        other_item = OrderItem.objects.create(
            order=order, product=other_product, product_name=other_product.name,
            seller_name=other_seller.store_name, unit_price=Decimal("200.00"), quantity=1,
        )
        CommissionEntry.objects.create(
            order_item=item, seller=seller, buyer=buyer, order_reference=f"ORDER-{order.pk}",
            currency="UGX", gross_amount=Decimal("100.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("5.00"), seller_net_amount=Decimal("95.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key=f"statement-item:{item.pk}",
        )
        CommissionEntry.objects.create(
            order_item=other_item, seller=other_seller, buyer=buyer,
            order_reference=f"ORDER-{order.pk}", currency="UGX",
            gross_amount=Decimal("200.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("10.00"), seller_net_amount=Decimal("190.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key=f"statement-item:{other_item.pk}",
        )
        self.client.force_authenticate(self.seller_user)

    def test_seller_statement_only_returns_own_commission_entries(self):
        response = self.client.get("/api/commissions/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["product_name"], "Statement Product")

    def test_seller_cannot_modify_commission_entry(self):
        response = self.client.patch(
            "/api/commissions/1/",
            {"commission_rate": "0.00", "status": "approved"},
            format="json",
        )
        self.assertEqual(response.status_code, 405)


class ConfirmedRefundAuditTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem, RefundRequest
        from sellers.models import SellerProfile
        from .models import CommissionEntry

        User = get_user_model()
        self.customer = User.objects.create_user(
            username="refund-audit-customer", email="refund-audit-customer@example.test"
        )
        self.seller_user = User.objects.create_user(
            username="refund-audit-seller", email="refund-audit-seller@example.test"
        )
        self.finance_user = User.objects.create_user(
            username="refund-audit-finance", email="refund-audit-finance@example.test", is_staff=True
        )
        finance_supervisors, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "supervisor")
        )
        self.finance_user.groups.add(finance_supervisors)
        self.finance_viewer = User.objects.create_user(
            username="refund-audit-viewer", email="refund-audit-viewer@example.test", is_staff=True
        )
        finance_viewers, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "viewer")
        )
        self.finance_viewer.groups.add(finance_viewers)
        self.unscoped_staff = User.objects.create_user(
            username="refund-audit-unscoped", email="refund-audit-unscoped@example.test", is_staff=True
        )
        seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Refund Audit Store",
            store_slug="refund-audit-store",
        )
        category = Category.objects.create(name="Refund Audit Category", slug="refund-audit-category")
        product = Product.objects.create(
            name="Refund Audit Product", slug="refund-audit-product", category=category,
            seller=seller, sku="REFUND-AUDIT-001", price=Decimal("100.00"),
            currency="UGX", stock_quantity=1, status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED, currency="UGX",
            subtotal=Decimal("100.00"), total=Decimal("100.00"),
            payment_method="cash_on_delivery",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price=Decimal("100.00"), quantity=1,
        )
        from group_finance.models import LedgerAccount, MarketplaceCommissionPostingMap
        from group_finance.services import post_marketplace_commission_entry
        clearing = LedgerAccount.objects.create(code="REF-CLEAR", name="Refund clearing", account_type="asset", normal_balance="debit")
        revenue = LedgerAccount.objects.create(code="REF-REV", name="Refund commission revenue", account_type="income", normal_balance="credit")
        payable = LedgerAccount.objects.create(code="REF-PAY", name="Refund seller payable", account_type="liability", normal_balance="credit")
        MarketplaceCommissionPostingMap.objects.create(
            clearing_asset_account=clearing, commission_income_account=revenue,
            seller_payable_account=payable,
        )
        self.entry = CommissionEntry.objects.create(
            order_item=item, seller=seller, buyer=self.customer,
            order_reference=f"ORDER-{order.pk}", currency="UGX",
            gross_amount=Decimal("100.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("5.00"), seller_net_amount=Decimal("95.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.COD_DELIVERED,
            idempotency_key=f"refund-audit-entry:{item.pk}",
        )
        post_marketplace_commission_entry(self.entry, self.finance_user)
        self.refund_reviewer = User.objects.create_user(
            username="refund-audit-approver", email="refund-audit-approver@example.test", is_staff=True
        )
        self.refund_reviewer.groups.add(finance_supervisors)
        self.refund = RefundRequest.objects.create(
            order_item=item, customer=self.customer,
            requested_amount=Decimal("40.00"), reason="Item arrived damaged.",
            status=RefundRequest.Status.APPROVED, reviewed_by=self.refund_reviewer,
        )

    def settle(self):
        from .services import record_confirmed_refund
        return record_confirmed_refund(
            commission_entry_id=self.entry.pk,
            refunded_gross_amount="40.00",
            refund_reference="REFUND-AUDIT-001",
            provider_reference="PROVIDER-AUDIT-001",
            evidence_reference="BANK-STATEMENT-ROW-77",
            reason="Provider confirmed the partial refund.",
            idempotency_key="refund-audit-idempotency-001",
            processed_by=self.finance_user,
            refund_request_id=self.refund.pk,
        )

    def test_refund_approver_cannot_record_provider_confirmation(self):
        from .services import record_confirmed_refund
        with self.assertRaisesMessage(ValueError, "cannot record its provider confirmation"):
            record_confirmed_refund(
                commission_entry_id=self.entry.pk,
                refunded_gross_amount="40.00",
                refund_reference="REFUND-SELF-APPROVED",
                provider_reference="PROVIDER-SELF-APPROVED",
                evidence_reference="STATEMENT-SELF-APPROVED",
                reason="Attempted self-confirmation.",
                idempotency_key="refund-self-approval-test",
                processed_by=self.refund_reviewer,
                refund_request_id=self.refund.pk,
            )

    def test_provider_confirmed_refund_records_event_and_customer_notification(self):
        from orders.models import RefundRequest, RefundRequestEvent
        from notifications.models import Notification
        adjustment, created = self.settle()
        self.assertTrue(created)
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, RefundRequest.Status.REFUNDED)
        event = RefundRequestEvent.objects.get(refund_request=self.refund)
        self.assertEqual(event.from_status, RefundRequest.Status.APPROVED)
        self.assertEqual(event.to_status, RefundRequest.Status.REFUNDED)
        self.assertEqual(event.action, "finance_provider_refund_confirmed")
        self.assertEqual(event.actor, self.finance_user)
        self.assertEqual(
            Notification.objects.filter(
                user=self.customer, related_type="refund_request", related_id=self.refund.pk
            ).count(), 1
        )
        self.assertEqual(adjustment.commission_reversal_amount, Decimal("2.00"))
        self.assertEqual(adjustment.seller_net_reversal_amount, Decimal("38.00"))
        from group_finance.models import JournalEntry, JournalLine
        journal = JournalEntry.objects.get(reference=f"AUTO-MARKETPLACE-REFUND-{adjustment.pk}")
        self.assertEqual(journal.status, JournalEntry.Status.POSTED)
        lines = list(JournalLine.objects.filter(journal=journal).select_related("account"))
        self.assertEqual(sum((line.debit for line in lines)), Decimal("40.00"))
        self.assertEqual(sum((line.credit for line in lines)), Decimal("40.00"))
        self.assertEqual(next(line.debit for line in lines if line.account.account_type == "liability"), Decimal("38.00"))
        self.assertEqual(next(line.debit for line in lines if line.account.account_type == "income"), Decimal("2.00"))
        with self.assertRaisesMessage(ValueError, "immutable"):
            event.save()
        with self.assertRaisesMessage(ValueError, "cannot be deleted"):
            event.delete()

    def test_confirmed_refund_retry_is_idempotent_and_does_not_duplicate_audit(self):
        from orders.models import RefundRequestEvent
        from commissions.models import RefundAdjustment
        from notifications.models import Notification
        first, created_first = self.settle()
        second, created_second = self.settle()
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(RefundAdjustment.objects.count(), 1)
        from group_finance.models import JournalEntry
        self.assertEqual(JournalEntry.objects.filter(reference__startswith="AUTO-MARKETPLACE-REFUND-").count(), 1)
        self.assertEqual(RefundRequestEvent.objects.filter(refund_request=self.refund).count(), 1)
        self.assertEqual(
            Notification.objects.filter(
                user=self.customer, related_type="refund_request", related_id=self.refund.pk
            ).count(), 1
        )


    def test_settlement_rejects_linked_return_that_is_no_longer_received(self):
        from shipping.models import ReturnRequest
        linked_return = ReturnRequest.objects.create(
            order=self.entry.order_item.order,
            order_item=self.entry.order_item,
            user=self.customer,
            reason="Returned item requires inspection.",
            status=ReturnRequest.Status.RECEIVED,
        )
        self.refund.return_request = linked_return
        self.refund.save(update_fields=["return_request"])
        linked_return.status = ReturnRequest.Status.COLLECTED
        linked_return.save(update_fields=["status"])
        with self.assertRaisesMessage(ValueError, "must remain received and inspected"):
            self.settle()


    def test_staff_finance_reconciliation_api_lists_approved_refund_and_commission_snapshot(self):
        self.client.force_login(self.finance_user)
        response = self.client.get("/api/commissions/refund-reconciliation/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["refund_request_id"], self.refund.pk)
        self.assertEqual(row["commission_entry_id"], self.entry.pk)
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["requested_amount"], "40.00")

    def test_finance_reconciliation_requires_explicit_finance_scope(self):
        self.client.force_login(self.unscoped_staff)
        response = self.client.get("/api/commissions/refund-reconciliation/")
        self.assertEqual(response.status_code, 403)

    def test_finance_viewer_can_read_but_cannot_record_confirmed_refund(self):
        self.client.force_login(self.finance_viewer)
        read_response = self.client.get("/api/commissions/refund-reconciliation/")
        self.assertEqual(read_response.status_code, 200)
        write_response = self.client.post(
            "/api/commissions/refund-adjustments/",
            {
                "commission_entry_id": self.entry.pk,
                "refund_request_id": self.refund.pk,
                "refunded_gross_amount": "40.00",
                "refund_reference": "REFUND-VIEWER-001",
                "provider_reference": "BANK-VIEWER-001",
                "evidence_reference": "STATEMENT-VIEWER-001",
                "reason": "Provider refund confirmed by statement.",
            },
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="finance-viewer-idempotency-001",
        )
        self.assertEqual(write_response.status_code, 403)

    def test_unscoped_staff_cannot_record_confirmed_refund(self):
        self.client.force_login(self.unscoped_staff)
        response = self.client.post(
            "/api/commissions/refund-adjustments/",
            {
                "commission_entry_id": self.entry.pk,
                "refund_request_id": self.refund.pk,
                "refunded_gross_amount": "40.00",
                "refund_reference": "REFUND-UNSCOPED-001",
                "provider_reference": "BANK-UNSCOPED-001",
                "evidence_reference": "STATEMENT-UNSCOPED-001",
                "reason": "Provider refund confirmed by statement.",
            },
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="finance-unscoped-idempotency-001",
        )
        self.assertEqual(response.status_code, 403)

    def test_non_staff_cannot_read_finance_reconciliation_api(self):
        self.client.force_login(self.customer)
        response = self.client.get("/api/commissions/refund-reconciliation/")
        self.assertEqual(response.status_code, 403)


    def test_staff_can_record_provider_confirmed_refund_through_finance_api(self):
        self.client.force_login(self.finance_user)
        response = self.client.post(
            "/api/commissions/refund-adjustments/",
            {
                "commission_entry_id": self.entry.pk,
                "refund_request_id": self.refund.pk,
                "refunded_gross_amount": "40.00",
                "refund_reference": "REFUND-API-001",
                "provider_reference": "BANK-API-001",
                "evidence_reference": "STATEMENT-ROW-API-001",
                "reason": "Bank confirmation checked by finance.",
            },
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="finance-api-idempotency-001",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["created"])
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "refunded")
        self.assertEqual(response.data["refunded_gross_amount"], "40.00")
