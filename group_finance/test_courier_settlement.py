from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APITestCase

from group_finance.models import (
    CourierPayablePostingMap, JournalEntry, JournalLine, LedgerAccount,
)
from group_finance.services import resolve_courier_earning_hold, review_courier_earning, settle_courier_earning_with_evidence
from orders.models import Order
from payments.models import Payment
from shipping.courier_earnings import create_courier_earning_for_delivery
from shipping.models import (
    CourierDispatchJob, CourierEarning, CourierEarningRate,
    CourierPayoutDestination, DeliveryPartnerApplication, DeliveryProof, Shipment,
)


class CourierFinanceSettlementTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(username="courier-fin-customer", email="courier-fin-customer@example.test")
        self.courier = User.objects.create_user(username="courier-fin-payee", email="courier-fin-payee@example.test")
        self.delivery_actor = User.objects.create_user(username="courier-fin-delivery", email="courier-fin-delivery@example.test")
        self.rate_creator = User.objects.create_user(username="courier-fin-rate-creator", email="courier-fin-rate-creator@example.test")
        self.rate_approver = User.objects.create_user(username="courier-fin-rate-approver", email="courier-fin-rate-approver@example.test")
        self.destination_verifier = User.objects.create_user(username="courier-fin-destination-verifier", email="courier-fin-destination-verifier@example.test")
        self.finance_approver = User.objects.create_user(username="courier-fin-approver", email="courier-fin-approver@example.test", is_staff=True)
        self.finance_payer = User.objects.create_user(username="courier-fin-payer", email="courier-fin-payer@example.test", is_staff=True)

        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            payment_method="mtn_momo", currency="UGX",
            subtotal=Decimal("10000.00"), total=Decimal("10000.00"),
        )
        self.shipment = Shipment.objects.create(
            order=self.order, status=Shipment.Status.DELIVERED,
            actual_delivery_date=date.today(),
        )
        DeliveryProof.objects.create(
            shipment=self.shipment, recipient_name="Customer",
            method=DeliveryProof.Method.RECIPIENT, recorded_by=self.delivery_actor,
        )
        application = DeliveryPartnerApplication.objects.create(
            user=self.courier, full_name="Courier Finance Test", phone="+256700000101",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Kampala", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        CourierDispatchJob.objects.create(
            shipment=self.shipment, status=CourierDispatchJob.Status.ACCEPTED,
            opened_by=self.delivery_actor, accepted_by=application,
            accepted_at=timezone.now(),
        )
        rate = CourierEarningRate.objects.create(
            transport_mode=CourierEarningRate.TransportMode.BICYCLE,
            currency="UGX", amount_per_delivery=Decimal("5000.00"),
            effective_from=date.today(), is_active=True,
            created_by=self.rate_creator, approved_by=self.rate_approver,
            approved_at=timezone.now(),
        )
        Payment.objects.create(
            order=self.order, user=self.customer, provider="mtn_momo",
            reference="MTN-COURIER-FIN-TEST-001",
            amount=Decimal("10000.00"), currency="UGX",
            status=Payment.Status.SUCCEEDED,
        )
        self.earning = create_courier_earning_for_delivery(self.shipment.pk, actor=self.delivery_actor)

        self.expense = LedgerAccount.objects.create(
            code="COURIER-EXP", name="Courier Delivery Expense",
            account_type=LedgerAccount.AccountType.EXPENSE,
            normal_balance=LedgerAccount.NormalBalance.DEBIT,
        )
        self.payable = LedgerAccount.objects.create(
            code="COURIER-PAY", name="Courier Payable",
            account_type=LedgerAccount.AccountType.LIABILITY,
            normal_balance=LedgerAccount.NormalBalance.CREDIT,
        )
        self.clearing = LedgerAccount.objects.create(
            code="COURIER-CLR", name="Courier Payout Clearing",
            account_type=LedgerAccount.AccountType.ASSET,
            normal_balance=LedgerAccount.NormalBalance.DEBIT,
        )
        CourierPayablePostingMap.objects.create(
            courier_expense_account=self.expense,
            courier_payable_account=self.payable,
            clearing_asset_account=self.clearing,
        )

    def verify_destination(self):
        return CourierPayoutDestination.objects.create(
            user=self.courier,
            method=CourierPayoutDestination.Method.MOBILE_MONEY,
            provider_name="MTN MoMo",
            masked_destination="+256 7** *** 1234",
            provider_recipient_reference="PROVIDER-OPAQUE-COURIER-001",
            status=CourierPayoutDestination.Status.VERIFIED,
            verification_evidence_reference="DESTINATION-CHECK-001",
            verified_by=self.destination_verifier,
            verified_at=timezone.now(),
        )

    def test_approval_requires_finance_verified_courier_destination(self):
        with self.assertRaises(ValidationError):
            review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        self.earning.refresh_from_db()
        self.assertEqual(self.earning.status, CourierEarning.Status.PENDING_REVIEW)
        self.assertFalse(JournalEntry.objects.filter(reference__contains="COURIER-EARNING").exists())

    def test_approval_posts_separate_expense_and_payable_journal(self):
        self.verify_destination()
        earning = review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        self.assertEqual(earning.status, CourierEarning.Status.APPROVED)
        journal = JournalEntry.objects.get(reference=f"AUTO-COURIER-EARNING-{earning.pk}-ACCRUAL")
        self.assertEqual(journal.status, JournalEntry.Status.POSTED)
        lines = list(JournalLine.objects.filter(journal=journal))
        self.assertEqual(len(lines), 2)
        self.assertTrue(any(line.account_id == self.expense.pk and line.debit == Decimal("5000.00") for line in lines))
        self.assertTrue(any(line.account_id == self.payable.pk and line.credit == Decimal("5000.00") for line in lines))
        self.assertEqual(earning.events.filter(action="approved").count(), 1)

    def test_delivery_actor_cannot_approve_same_earning(self):
        self.verify_destination()
        with self.assertRaises(ValidationError):
            review_courier_earning(self.earning.pk, self.delivery_actor, "approve")

    def test_settlement_requires_different_actor_and_complete_evidence(self):
        self.verify_destination()
        review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        with self.assertRaises(ValidationError):
            settle_courier_earning_with_evidence(
                self.earning.pk, self.finance_approver,
                "PROVIDER-TRANSFER-1", "BANK-STATEMENT-1", "RECON-1",
            )
        with self.assertRaises(ValidationError):
            settle_courier_earning_with_evidence(
                self.earning.pk, self.finance_payer,
                "PROVIDER-TRANSFER-1", "", "RECON-1",
            )
        self.earning.refresh_from_db()
        self.assertEqual(self.earning.status, CourierEarning.Status.APPROVED)

    def test_malformed_settlement_evidence_types_do_not_pay_or_post_journal(self):
        self.verify_destination()
        review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        endpoint_args = {
            "provider_reference": "PROVIDER-TRANSFER-MALFORMED-001",
            "evidence_reference": "BANK-STATEMENT-MALFORMED-001",
            "reconciliation_reference": "FINANCE-RECON-MALFORMED-001",
        }
        malformed_payloads = (
            {"provider_reference": [], "evidence_reference": endpoint_args["evidence_reference"],
             "reconciliation_reference": endpoint_args["reconciliation_reference"]},
            {"provider_reference": endpoint_args["provider_reference"], "evidence_reference": None,
             "reconciliation_reference": endpoint_args["reconciliation_reference"]},
            {"provider_reference": endpoint_args["provider_reference"],
             "evidence_reference": endpoint_args["evidence_reference"], "reconciliation_reference": ["bad"]},
        )
        for payload in malformed_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    settle_courier_earning_with_evidence(
                        self.earning.pk, self.finance_payer, **payload,
                    )
                self.earning.refresh_from_db()
                self.assertEqual(self.earning.status, CourierEarning.Status.APPROVED)
                self.assertFalse(self.earning.events.filter(action="paid").exists())
                self.assertFalse(JournalEntry.objects.filter(
                    reference=f"AUTO-COURIER-EARNING-{self.earning.pk}-SETTLEMENT"
                ).exists())

    def test_courier_review_rejects_malformed_decision_and_note(self):
        for decision, note in (([], ""), ("approve", []), (None, "review note")):
            with self.subTest(decision=decision, note=note):
                with self.assertRaises(ValidationError):
                    review_courier_earning(self.earning.pk, self.finance_approver, decision, note)
                self.earning.refresh_from_db()
                self.assertEqual(self.earning.status, CourierEarning.Status.PENDING_REVIEW)
                self.assertFalse(self.earning.events.filter(action__in=("approved", "rejected")).exists())

    def test_held_earning_rejects_non_text_reconciliation_note(self):
        CourierEarning.objects.filter(pk=self.earning.pk).update(
            status=CourierEarning.Status.ON_HOLD,
            hold_reason="Payment reconciliation was pending.",
        )
        for note in ([], None, {"reason": "not plain text"}):
            with self.subTest(note=note):
                with self.assertRaises(ValidationError):
                    resolve_courier_earning_hold(self.earning.pk, self.finance_approver, note)
                self.earning.refresh_from_db()
                self.assertEqual(self.earning.status, CourierEarning.Status.ON_HOLD)
                self.assertFalse(self.earning.events.filter(action="hold_resolved").exists())

    def test_settlement_clears_payable_only_with_evidence_and_distinct_actor(self):
        self.verify_destination()
        review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        earning = settle_courier_earning_with_evidence(
            self.earning.pk, self.finance_payer,
            "PROVIDER-TRANSFER-COURIER-001", "BANK-STATEMENT-COURIER-001",
            "FINANCE-RECON-COURIER-001",
        )
        self.assertEqual(earning.status, CourierEarning.Status.PAID)
        journal = JournalEntry.objects.get(reference=f"AUTO-COURIER-EARNING-{earning.pk}-SETTLEMENT")
        self.assertEqual(journal.status, JournalEntry.Status.POSTED)
        lines = list(JournalLine.objects.filter(journal=journal))
        self.assertTrue(any(line.account_id == self.payable.pk and line.debit == Decimal("5000.00") for line in lines))
        self.assertTrue(any(line.account_id == self.clearing.pk and line.credit == Decimal("5000.00") for line in lines))
        self.assertEqual(earning.events.filter(action="paid").count(), 1)
        with self.assertRaises(ValidationError):
            settle_courier_earning_with_evidence(
                self.earning.pk, self.finance_payer,
                "PROVIDER-TRANSFER-COURIER-001", "BANK-STATEMENT-COURIER-001",
                "FINANCE-RECON-COURIER-001",
            )

    def test_oversized_or_control_character_courier_evidence_is_rejected(self):
        self.verify_destination()
        review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        valid = {
            "provider_reference": "COURIER-PROVIDER-VALID",
            "evidence_reference": "COURIER-STATEMENT-VALID",
            "reconciliation_reference": "COURIER-RECON-VALID",
        }
        invalid_payloads = (
            {**valid, "provider_reference": "P" * 181},
            {**valid, "evidence_reference": "COURIER\nSTATEMENT"},
            {**valid, "reconciliation_reference": "RECON\x7fCHECK"},
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    settle_courier_earning_with_evidence(
                        self.earning.pk, self.finance_payer,
                        payload["provider_reference"],
                        payload["evidence_reference"],
                        payload["reconciliation_reference"],
                    )
                self.earning.refresh_from_db()
                self.assertEqual(self.earning.status, CourierEarning.Status.APPROVED)
                self.assertFalse(self.earning.events.filter(action="paid").exists())
                self.assertFalse(JournalEntry.objects.filter(
                    reference=f"AUTO-COURIER-PAYOUT-{self.earning.pk}"
                ).exists())

    def test_destination_change_after_approval_blocks_settlement(self):
        destination = self.verify_destination()
        review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        destination.masked_destination = "ending 9876"
        destination.save(update_fields=["masked_destination"])
        with self.assertRaises(ValidationError):
            settle_courier_earning_with_evidence(
                self.earning.pk, self.finance_payer,
                "PROVIDER-TRANSFER-COURIER-002", "BANK-STATEMENT-COURIER-002",
                "FINANCE-RECON-COURIER-002",
            )

    def test_reverification_of_same_masked_destination_after_approval_blocks_settlement(self):
        destination = self.verify_destination()
        review_courier_earning(self.earning.pk, self.finance_approver, "approve")
        destination.status = CourierPayoutDestination.Status.PENDING
        destination.provider_recipient_reference = ""
        destination.verification_evidence_reference = ""
        destination.verified_by = None
        destination.verified_at = None
        destination.save(update_fields=[
            "status", "provider_recipient_reference",
            "verification_evidence_reference", "verified_by", "verified_at",
        ])
        destination.status = CourierPayoutDestination.Status.VERIFIED
        destination.provider_recipient_reference = "PROVIDER-OPAQUE-COURIER-REPLACED"
        destination.verification_evidence_reference = "DESTINATION-CHECK-REPLACED"
        destination.verified_by = self.destination_verifier
        destination.verified_at = timezone.now() + timedelta(seconds=2)
        destination.save(update_fields=[
            "status", "provider_recipient_reference",
            "verification_evidence_reference", "verified_by", "verified_at",
        ])
        with self.assertRaises(ValidationError):
            settle_courier_earning_with_evidence(
                self.earning.pk, self.finance_payer,
                "PROVIDER-TRANSFER-COURIER-003", "BANK-STATEMENT-COURIER-003",
                "FINANCE-RECON-COURIER-003",
            )

    def test_courier_rate_creator_and_rate_approver_cannot_approve_earning(self):
        self.verify_destination()
        with self.assertRaises(ValidationError):
            review_courier_earning(self.earning.pk, self.rate_approver, "approve")


    def test_courier_finance_queue_requires_finance_supervisor_and_masks_recipient_token(self):
        from django.contrib.auth.models import Group

        self.verify_destination()
        self.client.force_authenticate(self.customer)
        denied = self.client.get("/api/admin/group-finance/courier-earnings/")
        self.assertEqual(denied.status_code, 403)

        supervisor_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:finance:supervisor"
        )
        self.finance_approver.groups.add(supervisor_group)
        self.client.force_authenticate(self.finance_approver)
        allowed = self.client.get("/api/admin/group-finance/courier-earnings/")
        self.assertEqual(allowed.status_code, 200, allowed.data)
        row = next(item for item in allowed.data["results"] if item["id"] == self.earning.pk)
        self.assertEqual(
            row["payout_destination"]["masked_destination"],
            "+256 7** *** 1234",
        )
        self.assertNotIn("provider_recipient_reference", row["payout_destination"])
        self.assertNotIn("PROVIDER-OPAQUE-COURIER-001", str(allowed.data))


    def test_held_earning_can_move_to_review_after_payment_reconciliation(self):
        from payments.models import Payment as PaymentRecord

        PaymentRecord.objects.filter(order=self.order).delete()
        CourierEarning.objects.filter(pk=self.earning.pk).update(
            status=CourierEarning.Status.ON_HOLD, rate=None, currency="",
            amount=None, payment_reference="", payment_amount=None,
            hold_reason="Payment reconciliation was pending.",
        )
        PaymentRecord.objects.create(
            order=self.order, user=self.customer, provider="mtn_momo",
            reference="MTN-COURIER-LATE-RECON-001",
            amount=Decimal("10000.00"), currency="UGX",
            status=PaymentRecord.Status.SUCCEEDED,
        )
        earning = resolve_courier_earning_hold(
            self.earning.pk, self.finance_approver,
            "Matched provider statement to the exact order, amount and UGX currency.",
        )
        self.assertEqual(earning.status, CourierEarning.Status.PENDING_REVIEW)
        self.assertEqual(earning.amount, Decimal("5000.00"))
        self.assertEqual(earning.payment_reference, "MTN-COURIER-LATE-RECON-001")
        self.assertEqual(earning.events.filter(action="hold_resolved").count(), 1)

    def test_cash_on_delivery_hold_cannot_be_released_by_manual_claim(self):
        self.order.payment_method = "cash_on_delivery"
        self.order.save(update_fields=["payment_method"])
        CourierEarning.objects.filter(pk=self.earning.pk).update(
            status=CourierEarning.Status.ON_HOLD, rate=None, currency="",
            amount=None, payment_reference="", payment_amount=None,
            hold_reason="Cash remittance not reconciled.",
        )
        with self.assertRaises(ValidationError):
            resolve_courier_earning_hold(
                self.earning.pk, self.finance_approver,
                "Courier says cash was collected.",
            )
        self.earning.refresh_from_db()
        self.assertEqual(self.earning.status, CourierEarning.Status.ON_HOLD)

    def test_cod_courier_hold_requires_approved_reconciliation_linked_to_payment(self):
        from payments.models import CODCashDeclaration, CODDeposit, CODReconciliation, Payment as PaymentRecord

        self.order.payment_method = "cash_on_delivery"
        self.order.save(update_fields=["payment_method"])
        PaymentRecord.objects.filter(order=self.order).delete()
        CourierEarning.objects.filter(pk=self.earning.pk).update(
            status=CourierEarning.Status.ON_HOLD, rate=None, currency="",
            amount=None, payment_reference="", payment_amount=None,
            hold_reason="COD deposit reconciliation pending.",
        )
        declaration = CODCashDeclaration.objects.create(
            order=self.order, shipment=self.shipment, courier=self.courier,
            declared_amount=Decimal("10000.00"), currency="UGX",
            expected_order_total=Decimal("10000.00"), expected_currency="UGX",
            collected_at=timezone.now(), evidence_reference="COD-COURIER-DECL-01",
        )
        deposit = CODDeposit.objects.create(
            provider="bank", provider_reference="COD-BANK-DEP-01",
            destination_code="ETG-CENTRAL-UGX", amount=Decimal("10000.00"),
            currency="UGX", deposited_at=timezone.now(),
            statement_evidence_reference="BANK-STATEMENT-LINE-01",
            recorded_by=self.finance_payer,
        )
        payment = PaymentRecord.objects.create(
            order=self.order, user=self.customer, provider="cash_on_delivery",
            reference="COD-RECON-APPROVED-01", amount=Decimal("10000.00"),
            currency="UGX", status=PaymentRecord.Status.SUCCEEDED,
        )
        CODReconciliation.objects.create(
            declaration=declaration, deposit=deposit, matched_amount=Decimal("10000.00"),
            currency="UGX", status=CODReconciliation.Status.APPROVED,
            recorded_by=self.destination_verifier, approved_by=self.finance_approver,
            approved_at=timezone.now(), payment=payment,
        )
        earning = resolve_courier_earning_hold(
            self.earning.pk, self.destination_verifier,
            "Approved central deposit reconciliation verified.",
        )
        self.assertEqual(earning.status, CourierEarning.Status.PENDING_REVIEW)
        self.assertEqual(earning.payment_reference, payment.reference)
    def test_delivery_actor_cannot_resolve_earning_hold(self):
        from payments.models import Payment as PaymentRecord

        PaymentRecord.objects.filter(order=self.order).delete()
        CourierEarning.objects.filter(pk=self.earning.pk).update(
            status=CourierEarning.Status.ON_HOLD, rate=None, currency="",
            amount=None, payment_reference="", payment_amount=None,
            hold_reason="Payment reconciliation was pending.",
        )
        PaymentRecord.objects.create(
            order=self.order, user=self.customer, provider="mtn_momo",
            reference="MTN-COURIER-LATE-RECON-002",
            amount=Decimal("10000.00"), currency="UGX",
            status=PaymentRecord.Status.SUCCEEDED,
        )
        with self.assertRaises(ValidationError):
            resolve_courier_earning_hold(
                self.earning.pk, self.delivery_actor,
                "Trying to resolve my own delivery record.",
            )
