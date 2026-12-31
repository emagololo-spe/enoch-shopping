from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APITestCase

from commissions.models import CommissionEntry, RefundAdjustment
from .models import SellerPayout, SellerPayoutDestination, SellerProfile


class SellerPayoutAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="payout-seller", email="payout-seller@example.test", password="test-password")
        self.seller = SellerProfile.objects.create(
            user=self.user, store_name="Payout Store", store_slug="payout-store",
            status=SellerProfile.Status.VERIFIED,
        )
        verifier = User.objects.create_user(
            username="payout-destination-verifier", email="payout-destination-verifier@example.test"
        )
        from django.utils import timezone
        SellerPayoutDestination.objects.create(
            seller=self.seller,
            method=SellerPayoutDestination.Method.MOBILE_MONEY,
            provider_name="MTN MoMo",
            masked_destination="******1234",
            provider_recipient_reference="PROVIDER-RECIPIENT-PAYOUT-TEST",
            status=SellerPayoutDestination.Status.VERIFIED,
            verification_evidence_reference="DESTINATION-CHECK-PAYOUT-TEST",
            verified_by=verifier,
            verified_at=timezone.now(),
        )
        buyer = User.objects.create_user(username="payout-buyer", email="payout-buyer@example.test")
        from group_finance.models import LedgerAccount, MarketplaceCommissionPostingMap
        from group_finance.services import post_marketplace_commission_entry
        clearing = LedgerAccount.objects.create(code="PAYOUT-CLEAR", name="Payout clearing", account_type="asset", normal_balance="debit")
        revenue = LedgerAccount.objects.create(code="PAYOUT-REV", name="Payout commission revenue", account_type="income", normal_balance="credit")
        payable = LedgerAccount.objects.create(code="PAYOUT-PAY", name="Payout seller payable", account_type="liability", normal_balance="credit")
        MarketplaceCommissionPostingMap.objects.create(
            clearing_asset_account=clearing, commission_income_account=revenue,
            seller_payable_account=payable,
        )
        self.entry = CommissionEntry.objects.create(
            order_item=self._order_item(buyer), seller=self.seller, buyer=buyer,
            order_reference="ORDER-PAYOUT-1", currency="UGX",
            gross_amount=Decimal("1000.00"), commission_rate=Decimal("5.00"),
            commission_amount=Decimal("50.00"), seller_net_amount=Decimal("950.00"),
            eligibility_event=CommissionEntry.EligibilityEvent.PAYMENT_CONFIRMED,
            idempotency_key="payout-entry-1",
            status=CommissionEntry.Status.APPROVED,
        )
        post_marketplace_commission_entry(self.entry, buyer)
        self.client.force_authenticate(self.user)

    def _order_item(self, buyer):
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        category = Category.objects.create(name="Payout Category", slug="payout-category")
        product = Product.objects.create(
            name="Payout Product", slug="payout-product", category=category,
            seller=self.seller, sku="PAYOUT-001", price=Decimal("1000.00"),
            currency="UGX", stock_quantity=1,
        )
        order = Order.objects.create(
            user=buyer, status=Order.Status.DELIVERED, currency="UGX",
            subtotal=Decimal("1000.00"), total=Decimal("1000.00"),
        )
        return OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=self.seller.store_name, unit_price=Decimal("1000.00"), quantity=1,
        )

    def test_seller_can_request_only_available_approved_balance(self):
        response = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "900.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="payout-request-001",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], SellerPayout.Status.PENDING)
        excessive = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "100.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="payout-request-002",
        )
        self.assertEqual(excessive.status_code, 400)

    def test_idempotent_retry_does_not_create_second_payout(self):
        payload = {"amount": "500.00", "currency": "UGX"}
        first = self.client.post(
            "/api/sellers/payouts/", payload, format="json",
            HTTP_IDEMPOTENCY_KEY="same-request-key",
        )
        second = self.client.post(
            "/api/sellers/payouts/", payload, format="json",
            HTTP_IDEMPOTENCY_KEY="same-request-key",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(SellerPayout.objects.count(), 1)

    def test_failed_payout_releases_reserved_balance(self):
        payout = SellerPayout.objects.create(
            seller=self.seller, amount=Decimal("900.00"), currency="UGX",
            idempotency_key="failed-release",
        )
        payout.status = SellerPayout.Status.FAILED
        payout.save()
        response = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "900.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="after-failure",
        )
        self.assertEqual(response.status_code, 201)

    def test_paid_status_requires_settlement_evidence(self):
        payout = SellerPayout.objects.create(
            seller=self.seller, amount=Decimal("100.00"), currency="UGX",
            idempotency_key="no-evidence",
        )
        payout.status = SellerPayout.Status.PAID
        payout.provider_reference = "BANK-TRANSFER-REF"
        payout.settlement_evidence_reference = "FINANCE-EVIDENCE-001"
        from django.contrib.auth import get_user_model
        staff = get_user_model().objects.create_superuser(
            username="payout-finance", email="finance@example.test", password="test-password"
        )
        payout.settled_by = staff
        from django.utils import timezone
        payout.settled_at = timezone.now()
        with self.assertRaisesMessage(ValueError, "refund reconciliation"):
            payout.save()
        payout.refund_reconciliation_reference = "REFUND-RECON-001"
        payout.save()
        payout.refresh_from_db()
        self.assertEqual(payout.status, SellerPayout.Status.PAID)

    def test_confirmed_refund_reduces_available_payout_balance(self):
        staff = get_user_model().objects.create_superuser(
            username="payout-refund-finance", email="payout-refund-finance@example.test",
            password="test-password",
        )
        RefundAdjustment.objects.create(
            commission_entry=self.entry,
            refund_reference="REFUND-PAYOUT-001",
            provider_reference="PROVIDER-PAYOUT-001",
            evidence_reference="EVIDENCE-PAYOUT-001",
            reason="Provider confirmed partial refund",
            currency="UGX",
            refunded_gross_amount=Decimal("250.00"),
            commission_reversal_amount=Decimal("12.50"),
            seller_net_reversal_amount=Decimal("237.50"),
            idempotency_key="payout-refund-adjustment-001",
            processed_by=staff,
        )
        too_much = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "713.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="after-refund-too-much",
        )
        self.assertEqual(too_much.status_code, 400)
        valid = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "712.50", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="after-refund-valid",
        )
        self.assertEqual(valid.status_code, 201)



    def test_paid_payout_posts_balanced_seller_liability_reduction_once(self):
        from django.utils import timezone
        from group_finance.models import JournalEntry, JournalLine
        from group_finance.services import settle_seller_payout
        staff = get_user_model().objects.create_superuser(
            username="payout-ledger-staff", email="payout-ledger@example.test",
            password="test-password",
        )
        payout = SellerPayout.objects.create(
            seller=self.seller, amount=Decimal("100.00"), currency="UGX",
            idempotency_key="ledger-paid-payout", status=SellerPayout.Status.PAID,
            provider_reference="BANK-PAID-100",
            settlement_evidence_reference="BANK-STATEMENT-100",
            refund_reconciliation_reference="REFUND-CHECK-100",
            settled_by=staff, settled_at=timezone.now(),
        )
        first = settle_seller_payout(payout.pk, staff)
        second = settle_seller_payout(payout.pk, staff)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(first.status, JournalEntry.Status.POSTED)
        lines = list(JournalLine.objects.filter(journal=first).select_related("account"))
        self.assertEqual(sum((line.debit for line in lines)), Decimal("100.00"))
        self.assertEqual(sum((line.credit for line in lines)), Decimal("100.00"))
        self.assertEqual(next(line.debit for line in lines if line.account.account_type == "liability"), Decimal("100.00"))
        self.assertEqual(next(line.credit for line in lines if line.account.account_type == "asset"), Decimal("100.00"))
        self.assertEqual(JournalEntry.objects.filter(reference=f"AUTO-SELLER-PAYOUT-{payout.pk}").count(), 1)

    def test_wallet_statement_reconciles_earnings_refunds_and_payout_reservations(self):
        staff = get_user_model().objects.create_superuser(
            username="wallet-audit-staff", email="wallet-audit@example.test",
            password="test-password",
        )
        RefundAdjustment.objects.create(
            commission_entry=self.entry,
            refund_reference="WALLET-REFUND-001",
            provider_reference="WALLET-PROVIDER-001",
            evidence_reference="WALLET-EVIDENCE-001",
            reason="Confirmed partial refund",
            currency="UGX",
            refunded_gross_amount=Decimal("250.00"),
            commission_reversal_amount=Decimal("12.50"),
            seller_net_reversal_amount=Decimal("237.50"),
            idempotency_key="wallet-refund-001",
            processed_by=staff,
        )
        SellerPayout.objects.create(
            seller=self.seller, amount=Decimal("100.00"), currency="UGX",
            idempotency_key="wallet-pending-001",
        )
        response = self.client.get("/api/sellers/wallet/")
        self.assertEqual(response.status_code, 200)
        balance = response.data["balances"][0]
        self.assertEqual(balance["approved_seller_earnings"], "950.00")
        self.assertEqual(balance["refund_reversals"], "237.50")
        self.assertEqual(balance["pending_payouts"], "100.00")
        self.assertEqual(balance["available_balance"], "612.50")


    def test_destination_reverification_invalidates_existing_payout_request_and_approval(self):
        from datetime import timedelta
        from django.utils import timezone
        from group_finance.services import review_seller_payout, settle_seller_payout_with_evidence

        destination = SellerPayoutDestination.objects.get(seller=self.seller)
        request = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "100.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="destination-snapshot-review",
        )
        self.assertEqual(request.status_code, 201)
        payout = SellerPayout.objects.get(pk=request.data["id"])

        destination.verified_at = destination.verified_at + timedelta(seconds=1)
        destination.save(update_fields=["verified_at"])
        finance_reviewer = get_user_model().objects.create_user(
            username="seller-payout-snapshot-reviewer",
            email="seller-payout-snapshot-reviewer@example.test",
        )
        with self.assertRaisesMessage(ValidationError, "re-verified"):
            review_seller_payout(payout.pk, finance_reviewer, "approve")
        payout.refresh_from_db()
        self.assertEqual(payout.status, SellerPayout.Status.PENDING)

        # A new request snapshots the new verification, then a second
        # verification cycle must invalidate settlement after review.
        self.client.force_authenticate(self.user)
        second = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "100.00", "currency": "UGX"},
            format="json", HTTP_IDEMPOTENCY_KEY="destination-snapshot-settle",
        )
        self.assertEqual(second.status_code, 201)
        payout2 = SellerPayout.objects.get(pk=second.data["id"])
        finance_reviewer2 = get_user_model().objects.create_user(
            username="seller-payout-snapshot-reviewer-2",
            email="seller-payout-snapshot-reviewer-2@example.test",
        )
        review_seller_payout(payout2.pk, finance_reviewer2, "approve")

        destination.refresh_from_db()
        destination.verified_at = destination.verified_at + timedelta(seconds=1)
        destination.save(update_fields=["verified_at"])
        finance_payer = get_user_model().objects.create_user(
            username="seller-payout-snapshot-payer",
            email="seller-payout-snapshot-payer@example.test",
        )
        with self.assertRaisesMessage(ValidationError, "verification has changed"):
            settle_seller_payout_with_evidence(
                payout2.pk, finance_payer, "BANK-REF-SNAPSHOT",
                "BANK-EVIDENCE-SNAPSHOT", "REFUND-CHECK-SNAPSHOT",
            )
        payout2.refresh_from_db()
        self.assertEqual(payout2.status, SellerPayout.Status.PROCESSING)
