from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APITestCase

from .models import (BusinessDivision, Expense, ExpenseCategory, FinanceAuditEvent,
                     LedgerAccount, LedgerPostingMap, JournalEntry, JournalLine)


class GroupFinanceAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="etg-finance-staff", email="etg-finance@example.test",
            password="strong-test-password",
        )
        self.user = User.objects.create_user(
            username="etg-finance-user", email="etg-finance-user@example.test",
            password="strong-test-password",
        )
        self.reviewer = User.objects.create_user(
            username="etg-finance-reviewer", email="etg-finance-reviewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.payer = User.objects.create_user(
            username="etg-finance-payer", email="etg-finance-payer@example.test",
            password="strong-test-password", is_staff=True,
        )
        finance_supervisor = Group.objects.create(name="ETG:DIVISION:finance:supervisor")
        self.reviewer.groups.add(finance_supervisor)
        self.payer.groups.add(finance_supervisor)
        self.division = BusinessDivision.objects.get(code="enock-shopping-center")
        self.category = ExpenseCategory.objects.get(code="software-services")
        cash = LedgerAccount.objects.create(code="TEST-CASH", name="Test cash", account_type="asset", normal_balance="debit")
        expense_account = LedgerAccount.objects.create(code="TEST-EXP", name="Test expense", account_type="expense", normal_balance="debit")
        LedgerPostingMap.objects.create(source_type="paid_expense", debit_account=expense_account, credit_account=cash)

    def create_expense(self):
        self.client.force_authenticate(self.staff)
        return self.client.post("/api/admin/group-finance/expenses/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "description": "Monthly hosting service",
            "amount": "150000.00",
            "currency": "UGX",
            "expense_date": "2026-12-25",
        }, format="json")

    def test_group_finance_endpoints_are_staff_only(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/admin/group-finance/dashboard/")
        self.assertEqual(response.status_code, 403)
        response = self.client.get("/api/admin/group-finance/divisions/")
        self.assertEqual(response.status_code, 403)

    def test_seeded_divisions_cover_etg_products(self):
        codes = set(BusinessDivision.objects.values_list("code", flat=True))
        self.assertTrue({
            "etg-head-office", "enock-shopping-center", "enock-smart-pos",
            "enock-freenet", "enock-digital-marketing",
            "etg-research-development",
        }.issubset(codes))

    def test_expense_submission_ignores_client_status_and_creates_audit_on_review(self):
        response = self.create_expense()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], Expense.Status.SUBMITTED)
        self.assertEqual(response.data["submitted_by"], self.staff.pk)
        self.client.force_authenticate(self.reviewer)
        review = self.client.post(
            f"/api/admin/group-finance/expenses/{response.data['id']}/review/",
            {"decision": "approve", "review_note": "Invoice checked."},
            format="json",
        )
        self.assertEqual(review.status_code, 200, review.data)
        self.assertEqual(review.data["status"], Expense.Status.APPROVED)
        self.assertEqual(FinanceAuditEvent.objects.filter(
            entity_type="expense", object_id=response.data["id"], action="approved"
        ).count(), 1)

    def test_expense_must_be_approved_and_have_evidence_before_paid(self):
        response = self.create_expense()
        expense_id = response.data["id"]
        denied = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/settle/",
            {"payment_reference": "BANK-123", "evidence_reference": "RECEIPT-123"},
            format="json",
        )
        self.assertEqual(denied.status_code, 400)
        self.client.force_authenticate(self.reviewer)
        self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/review/",
            {"decision": "approve"}, format="json",
        )
        self.client.force_authenticate(self.payer)
        missing = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/settle/",
            {"payment_reference": "BANK-123"}, format="json",
        )
        self.assertEqual(missing.status_code, 400)
        paid = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/settle/",
            {"payment_reference": "BANK-123", "evidence_reference": "RECEIPT-123"},
            format="json",
        )
        self.assertEqual(paid.status_code, 200, paid.data)
        self.assertEqual(paid.data["status"], Expense.Status.PAID)
        self.assertEqual(paid.data["paid_by"], self.payer.pk)
        self.assertTrue(JournalEntry.objects.filter(reference=f"AUTO-PAID_EXPENSE-{expense_id}", status="posted").exists())
        self.assertEqual(JournalLine.objects.filter(journal__reference=f"AUTO-PAID_EXPENSE-{expense_id}").count(), 2)

    def test_expense_rejection_requires_a_reason_and_keeps_item_pending(self):
        response = self.create_expense()
        expense_id = response.data["id"]
        self.client.force_authenticate(self.reviewer)
        rejected = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/review/",
            {"decision": "reject", "review_note": "   "}, format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        expense = Expense.objects.get(pk=expense_id)
        self.assertEqual(expense.status, Expense.Status.SUBMITTED)
        self.assertIsNone(expense.reviewed_by_id)
        self.assertFalse(FinanceAuditEvent.objects.filter(
            entity_type="expense", object_id=expense_id
        ).exists())

    def test_malformed_expense_review_inputs_return_400_without_mutation(self):
        response = self.create_expense()
        expense_id = response.data["id"]
        self.client.force_authenticate(self.reviewer)
        endpoint = f"/api/admin/group-finance/expenses/{expense_id}/review/"
        for payload in (
            {"decision": [], "review_note": "Invalid decision type."},
            {"decision": "reject", "review_note": ["not", "plain", "text"]},
            {"decision": "reject", "review_note": None},
        ):
            with self.subTest(payload=payload):
                result = self.client.post(endpoint, payload, format="json")
                self.assertEqual(result.status_code, 400, result.data)
                expense = Expense.objects.get(pk=expense_id)
                self.assertEqual(expense.status, Expense.Status.SUBMITTED)
                self.assertIsNone(expense.reviewed_by_id)
                self.assertFalse(FinanceAuditEvent.objects.filter(
                    entity_type="expense", object_id=expense_id
                ).exists())

    def test_rejected_expense_cannot_be_settled(self):
        response = self.create_expense()
        expense_id = response.data["id"]
        self.client.force_authenticate(self.reviewer)
        rejected = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/review/",
            {"decision": "reject", "review_note": "No supporting invoice."},
            format="json",
        )
        self.assertEqual(rejected.data["status"], Expense.Status.REJECTED)
        paid = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/settle/",
            {"payment_reference": "BANK-124", "evidence_reference": "RECEIPT-124"},
            format="json",
        )
        self.assertEqual(paid.status_code, 400)

    def test_budget_requires_approval_before_dashboard_counts_it(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/admin/group-finance/budgets/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "period_start": "2026-12-01",
            "period_end": "2026-12-31",
            "amount": "1000000.00",
            "currency": "UGX",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "draft")
        self.client.force_authenticate(self.staff)
        self_approval = self.client.post(
            f"/api/admin/group-finance/budgets/{response.data['id']}/approve/",
            {}, format="json",
        )
        self.assertEqual(self_approval.status_code, 400)
        self.client.force_authenticate(self.reviewer)
        approved = self.client.post(
            f"/api/admin/group-finance/budgets/{response.data['id']}/approve/",
            {}, format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data["status"], "approved")
        dashboard = self.client.get("/api/admin/group-finance/dashboard/")
        row = next(item for item in dashboard.data["division_balances"] if item["division_code"] == self.division.code)
        self.assertEqual(row["approved_budget"], "1000000.00")

    def test_budget_cannot_be_approved_for_inactive_division_or_category(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/admin/group-finance/budgets/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "period_start": "2027-01-01",
            "period_end": "2027-01-31",
            "amount": "500000.00",
            "currency": "UGX",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        budget_id = response.data["id"]
        self.division.is_active = False
        self.division.save(update_fields=["is_active"])
        self.client.force_authenticate(self.reviewer)
        denied = self.client.post(
            f"/api/admin/group-finance/budgets/{budget_id}/approve/", {}, format="json"
        )
        self.assertEqual(denied.status_code, 400, denied.data)
        from .models import Budget
        budget = Budget.objects.get(pk=budget_id)
        self.assertEqual(budget.status, Budget.Status.DRAFT)
        self.assertIsNone(budget.approved_by_id)
        self.assertFalse(FinanceAuditEvent.objects.filter(
            entity_type="budget", object_id=budget_id
        ).exists())

        self.division.is_active = True
        self.division.save(update_fields=["is_active"])
        self.client.force_authenticate(self.staff)
        category_budget_response = self.client.post("/api/admin/group-finance/budgets/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "period_start": "2027-02-01",
            "period_end": "2027-02-28",
            "amount": "250000.00",
            "currency": "UGX",
        }, format="json")
        self.assertEqual(category_budget_response.status_code, 201, category_budget_response.data)
        category_budget_id = category_budget_response.data["id"]
        self.category.is_active = False
        self.category.save(update_fields=["is_active"])
        self.client.force_authenticate(self.reviewer)
        category_denied = self.client.post(
            f"/api/admin/group-finance/budgets/{category_budget_id}/approve/", {}, format="json"
        )
        self.assertEqual(category_denied.status_code, 400, category_denied.data)
        category_budget = Budget.objects.get(pk=category_budget_id)
        self.assertEqual(category_budget.status, Budget.Status.DRAFT)
        self.assertIsNone(category_budget.approved_by_id)
        self.assertFalse(FinanceAuditEvent.objects.filter(
            entity_type="budget", object_id=category_budget_id
        ).exists())

    def test_budget_submission_rejects_inactive_category_and_reversed_dates(self):
        from .models import Budget
        self.client.force_authenticate(self.staff)
        self.category.is_active = False
        self.category.save(update_fields=["is_active"])
        inactive_category = self.client.post("/api/admin/group-finance/budgets/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "period_start": "2027-03-01",
            "period_end": "2027-03-31",
            "amount": "300000.00",
            "currency": "UGX",
        }, format="json")
        self.assertEqual(inactive_category.status_code, 400, inactive_category.data)
        self.assertEqual(Budget.objects.count(), 0)

        self.category.is_active = True
        self.category.save(update_fields=["is_active"])
        reversed_period = self.client.post("/api/admin/group-finance/budgets/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "period_start": "2027-04-30",
            "period_end": "2027-04-01",
            "amount": "300000.00",
            "currency": "UGX",
        }, format="json")
        self.assertEqual(reversed_period.status_code, 400, reversed_period.data)
        self.assertEqual(Budget.objects.count(), 0)

    def test_budget_submission_rejects_non_ascii_currency_code(self):
        from .models import Budget
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/admin/group-finance/budgets/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "period_start": "2027-06-01",
            "period_end": "2027-06-30",
            "amount": "100000.00",
            "currency": "UGÜ",
        }, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(Budget.objects.count(), 0)

    def test_budget_submission_rejects_zero_and_negative_amounts(self):
        from .models import Budget
        self.client.force_authenticate(self.staff)
        for amount in ("0.00", "-1.00"):
            with self.subTest(amount=amount):
                response = self.client.post("/api/admin/group-finance/budgets/", {
                    "division": self.division.pk,
                    "category": self.category.pk,
                    "period_start": "2027-05-01",
                    "period_end": "2027-05-31",
                    "amount": amount,
                    "currency": "UGX",
                }, format="json")
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(Budget.objects.count(), 0)

    def test_refund_queue_distinguishes_finance_approval_from_provider_confirmation(self):
        from orders.models import Order, OrderItem, RefundRequest
        from catalog.models import Category, Product
        category = Category.objects.create(name="Refund queue test", slug="refund-queue-test")
        product = Product.objects.create(
            name="Refund queue item", slug="refund-queue-item", category=category,
            sku="REFUND-QUEUE-001", price=Decimal("10000.00"), currency="UGX",
            stock_quantity=0,
        )
        customer = get_user_model().objects.create_user(
            username="refund-queue-customer", email="refund-queue-customer@example.test"
        )
        order = Order.objects.create(
            user=customer, status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery", currency="UGX",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            unit_price=Decimal("10000.00"), quantity=1,
        )
        pending = RefundRequest.objects.create(
            order_item=item, customer=customer, requested_amount=Decimal("3000.00"),
            reason="Item was damaged.",
        )
        approved = RefundRequest.objects.create(
            order_item=item, customer=customer, requested_amount=Decimal("2000.00"),
            reason="Partial refund approved.", status=RefundRequest.Status.APPROVED,
        )
        self.client.force_authenticate(self.reviewer)
        response = self.client.get("/api/admin/group-finance/operations/queues/?limit=20")
        self.assertEqual(response.status_code, 200, response.data)
        rows = {row["id"]: row for row in response.data["refunds"]}
        self.assertEqual(rows[pending.pk]["settlement_stage"], "finance_review_required")
        self.assertFalse(rows[pending.pk]["provider_refund_confirmed"])
        self.assertEqual(rows[approved.pk]["settlement_stage"], "awaiting_provider_refund")
        self.assertFalse(rows[approved.pk]["provider_refund_confirmed"])
        self.assertTrue(any("cannot perform a refund" in note for note in response.data["safety_notes"]))

    def test_audit_events_are_read_only(self):
        response = self.create_expense()
        self.client.force_authenticate(self.reviewer)
        self.client.post(
            f"/api/admin/group-finance/expenses/{response.data['id']}/review/",
            {"decision": "approve"}, format="json",
        )
        event = FinanceAuditEvent.objects.first()
        with self.assertRaises(Exception):
            event.delete()


    def test_expense_submitter_cannot_approve_and_reviewer_cannot_settle(self):
        response = self.create_expense()
        expense_id = response.data["id"]
        self_approval = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(self_approval.status_code, 400)
        self.client.force_authenticate(self.reviewer)
        approved = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(approved.status_code, 200)
        same_person_settlement = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/settle/",
            {"payment_reference": "BANK-SELF", "evidence_reference": "RECEIPT-SELF"},
            format="json",
        )
        self.assertEqual(same_person_settlement.status_code, 400)


    def test_staff_without_finance_scope_is_denied_and_viewer_is_read_only(self):
        viewer = get_user_model().objects.create_user(
            username="finance-viewer", email="finance-viewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        viewer.groups.add(Group.objects.create(name="ETG:DIVISION:finance:viewer"))
        unscoped = get_user_model().objects.create_user(
            username="finance-unscoped", email="finance-unscoped@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.client.force_authenticate(unscoped)
        self.assertEqual(self.client.get("/api/admin/group-finance/dashboard/").status_code, 403)
        self.client.force_authenticate(viewer)
        self.assertEqual(self.client.get("/api/admin/group-finance/dashboard/").status_code, 200)
        denied_write = self.client.post("/api/admin/group-finance/budgets/", {}, format="json")
        self.assertEqual(denied_write.status_code, 403)

    def test_finance_staff_can_submit_but_cannot_approve(self):
        staff = get_user_model().objects.create_user(
            username="finance-operator", email="finance-operator@example.test",
            password="strong-test-password", is_staff=True,
        )
        staff.groups.add(Group.objects.create(name="ETG:DIVISION:finance:staff"))
        self.client.force_authenticate(staff)
        response = self.client.post("/api/admin/group-finance/expenses/", {
            "division": self.division.pk, "category": self.category.pk,
            "description": "Operational software expense", "amount": "50000.00",
            "currency": "UGX", "expense_date": "2026-12-26",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        denied = self.client.post(
            f"/api/admin/group-finance/expenses/{response.data['id']}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(denied.status_code, 403)


class GroupFinanceIncomeTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.recorder = User.objects.create_superuser(
            username="income-recorder", email="income-recorder@example.test",
            password="strong-test-password",
        )
        self.reviewer = User.objects.create_user(
            username="income-reviewer", email="income-reviewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.reviewer.groups.add(Group.objects.get_or_create(
            name="ETG:DIVISION:finance:supervisor"
        )[0])
        self.division = BusinessDivision.objects.get(code="enock-shopping-center")
        cash = LedgerAccount.objects.create(code="TEST-INCOME-CASH", name="Test receipts", account_type="asset", normal_balance="debit")
        income_account = LedgerAccount.objects.create(code="TEST-INCOME", name="Test income", account_type="income", normal_balance="credit")
        LedgerPostingMap.objects.create(source_type="verified_income", debit_account=cash, credit_account=income_account)

    def create_income(self, evidence="BANK-STATEMENT-008"):
        self.client.force_authenticate(self.recorder)
        return self.client.post("/api/admin/group-finance/income/", {
            "division": self.division.pk,
            "description": "Digital services contract payment",
            "amount": "250000.00",
            "currency": "UGX",
            "income_date": "2026-12-25",
            "source_reference": "CONTRACT-INVOICE-008",
            "evidence_reference": evidence,
            "status": "verified",
            "recorded_by": self.reviewer.pk,
        }, format="json")

    def test_income_requires_independent_verification_and_updates_dashboard(self):
        response = self.create_income()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "recorded")
        self.assertEqual(response.data["recorded_by"], self.recorder.pk)
        own_review = self.client.post(
            f"/api/admin/group-finance/income/{response.data['id']}/review/",
            {"decision": "verify"}, format="json",
        )
        self.assertEqual(own_review.status_code, 400)
        self.client.force_authenticate(self.reviewer)
        verified = self.client.post(
            f"/api/admin/group-finance/income/{response.data['id']}/review/",
            {"decision": "verify"}, format="json",
        )
        self.assertEqual(verified.status_code, 200, verified.data)
        self.assertEqual(verified.data["status"], "verified")
        self.assertEqual(verified.data["verified_by"], self.reviewer.pk)
        dashboard = self.client.get("/api/admin/group-finance/dashboard/")
        row = next(item for item in dashboard.data["division_balances"] if item["division_code"] == self.division.code)
        self.assertEqual(row["verified_income"], "250000.00")

    def test_verified_income_cannot_be_reviewed_twice_or_posted_twice(self):
        response = self.create_income()
        self.assertEqual(response.status_code, 201, response.data)
        self.client.force_authenticate(self.reviewer)
        url = f"/api/admin/group-finance/income/{response.data['id']}/review/"
        first = self.client.post(url, {"decision": "verify"}, format="json")
        self.assertEqual(first.status_code, 200, first.data)
        second = self.client.post(
            url, {"decision": "reject", "verification_note": "Attempted duplicate review."},
            format="json",
        )
        self.assertEqual(second.status_code, 400, second.data)
        from .models import IncomeRecord
        record = IncomeRecord.objects.get(pk=response.data["id"])
        self.assertEqual(record.status, IncomeRecord.Status.VERIFIED)
        self.assertEqual(record.verified_by_id, self.reviewer.pk)
        self.assertEqual(FinanceAuditEvent.objects.filter(
            entity_type="income", object_id=record.pk
        ).count(), 1)
        self.assertEqual(JournalEntry.objects.filter(
            reference=f"AUTO-VERIFIED_INCOME-{record.pk}", status=JournalEntry.Status.POSTED
        ).count(), 1)

    def test_income_without_evidence_cannot_be_verified_and_rejection_needs_reason(self):
        response = self.create_income(evidence="")
        self.client.force_authenticate(self.reviewer)
        missing = self.client.post(
            f"/api/admin/group-finance/income/{response.data['id']}/review/",
            {"decision": "verify"}, format="json",
        )
        self.assertEqual(missing.status_code, 400)
        no_reason = self.client.post(
            f"/api/admin/group-finance/income/{response.data['id']}/review/",
            {"decision": "reject"}, format="json",
        )
        self.assertEqual(no_reason.status_code, 400)
        rejected = self.client.post(
            f"/api/admin/group-finance/income/{response.data['id']}/review/",
            {"decision": "reject", "verification_note": "No bank evidence supplied."},
            format="json",
        )
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self.assertEqual(rejected.data["status"], "rejected")


class GroupFinanceAssetRegisterTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="asset-register-staff", email="asset-staff@example.test",
            password="strong-test-password",
        )
        self.customer = User.objects.create_user(
            username="asset-register-customer", email="asset-customer@example.test",
            password="strong-test-password",
        )
        self.division = BusinessDivision.objects.get(code="enock-shopping-center")

    def asset_payload(self):
        return {
            "division": self.division.pk, "asset_tag": "ETG-ICT-0001",
            "asset_type": "Computer equipment", "name": "Development workstation",
            "description": "Workstation assigned to the software development unit.",
            "manufacturer": "Example manufacturer", "model_number": "MODEL-01",
            "serial_number": "SERIAL-0001", "acquired_on": "2026-12-25",
            "acquisition_cost": "1800000.00", "currency": "UGX", "condition": "good",
            "location": "ETG Head Office", "custodian_name": "IT Department",
            "source_reference": "PURCHASE-ORDER-001", "evidence_reference": "INVOICE-001",
        }

    def test_asset_register_is_staff_only_and_records_audit_event(self):
        self.client.force_authenticate(self.customer)
        denied = self.client.get("/api/admin/group-finance/assets/")
        self.assertEqual(denied.status_code, 403)
        self.client.force_authenticate(self.staff)
        created = self.client.post("/api/admin/group-finance/assets/", self.asset_payload(), format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["asset_tag"], "ETG-ICT-0001")
        self.assertEqual(created.data["recorded_by"], self.staff.pk)
        self.assertTrue(FinanceAuditEvent.objects.filter(entity_type="asset", object_id=created.data["id"], action="recorded").exists())
        listed = self.client.get("/api/admin/group-finance/assets/?division="+str(self.division.pk))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["results"]), 1)

    def test_asset_records_require_evidence_and_are_immutable(self):
        self.client.force_authenticate(self.staff)
        payload = self.asset_payload()
        payload["evidence_reference"] = ""
        rejected = self.client.post("/api/admin/group-finance/assets/", payload, format="json")
        self.assertEqual(rejected.status_code, 400)
        created = self.client.post("/api/admin/group-finance/assets/", self.asset_payload(), format="json")
        self.assertEqual(created.status_code, 201, created.data)
        from .models import AssetRecord
        asset = AssetRecord.objects.get(pk=created.data["id"])
        with self.assertRaises(Exception):
            asset.save()
        with self.assertRaises(Exception):
            asset.delete()

class GroupFinanceAssetLifecycleTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.recorder = User.objects.create_superuser(
            username="asset-event-recorder", email="asset-event-recorder@example.test",
            password="strong-test-password",
        )
        self.reviewer = User.objects.create_user(
            username="asset-event-reviewer", email="asset-event-reviewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.reviewer.groups.add(Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")[0])
        self.division = BusinessDivision.objects.get(code="enock-shopping-center")
        from .models import AssetRecord
        self.asset = AssetRecord.objects.create(
            division=self.division, asset_tag="ETG-LIFE-0001", asset_type="ICT equipment",
            name="Test laptop", acquired_on="2026-12-25", acquisition_cost="900000.00",
            currency="UGX", condition="good", location="Office A", custodian_name="IT",
            source_reference="PO-LIFE-01", evidence_reference="INVOICE-LIFE-01",
            recorded_by=self.recorder,
        )

    def create_event(self, **overrides):
        payload = {
            "asset": self.asset.pk, "event_type": "custody_transfer",
            "event_date": "2026-12-25", "description": "Transfer laptop to support team.",
            "previous_custodian": "IT", "new_custodian": "Support Team",
            "previous_location": "Office A", "new_location": "Office B",
            "source_reference": "HANDOVER-01", "evidence_reference": "SIGNED-HANDOVER-01",
        }
        payload.update(overrides)
        self.client.force_authenticate(self.recorder)
        return self.client.post("/api/admin/group-finance/asset-events/", payload, format="json")

    def test_asset_event_requires_independent_approval_and_writes_audit(self):
        created = self.create_event()
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["status"], "pending")
        self_approval = self.client.post(
            f"/api/admin/group-finance/asset-events/{created.data['id']}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(self_approval.status_code, 400)
        self.client.force_authenticate(self.reviewer)
        approved = self.client.post(
            f"/api/admin/group-finance/asset-events/{created.data['id']}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data["status"], "approved")
        self.assertEqual(FinanceAuditEvent.objects.filter(
            entity_type="asset_event", object_id=created.data["id"], action="approved"
        ).count(), 1)

    def test_asset_event_cannot_be_reviewed_twice_or_create_duplicate_audit(self):
        created = self.create_event()
        self.client.force_authenticate(self.reviewer)
        url = f"/api/admin/group-finance/asset-events/{created.data['id']}/review/"
        first = self.client.post(url, {"decision": "approve"}, format="json")
        self.assertEqual(first.status_code, 200, first.data)
        second = self.client.post(url, {"decision": "reject", "review_note": "Late change."}, format="json")
        self.assertEqual(second.status_code, 400, second.data)
        from .models import AssetEvent
        event = AssetEvent.objects.get(pk=created.data["id"])
        self.assertEqual(event.status, AssetEvent.Status.APPROVED)
        self.assertEqual(event.reviewed_by_id, self.reviewer.pk)
        self.assertEqual(FinanceAuditEvent.objects.filter(
            entity_type="asset_event", object_id=event.pk, action="approved"
        ).count(), 1)

    def test_asset_event_rejection_requires_reason_and_transfer_fields(self):
        missing_transfer = self.create_event(new_location="")
        self.assertEqual(missing_transfer.status_code, 400)
        created = self.create_event()
        self.client.force_authenticate(self.reviewer)
        no_reason = self.client.post(
            f"/api/admin/group-finance/asset-events/{created.data['id']}/review/",
            {"decision": "reject"}, format="json",
        )
        self.assertEqual(no_reason.status_code, 400)
        rejected = self.client.post(
            f"/api/admin/group-finance/asset-events/{created.data['id']}/review/",
            {"decision": "reject", "review_note": "Handover evidence is incomplete."}, format="json",
        )
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self.assertEqual(rejected.data["status"], "rejected")


    def test_dashboard_reports_marketplace_commission_balances_separately_by_currency(self):
        staff = get_user_model().objects.create_superuser(
            username="asset-lifecycle-dashboard-staff",
            email="asset-lifecycle-dashboard@example.test",
            password="strong-test-password",
        )
        self.client.force_authenticate(staff)
        response = self.client.get("/api/admin/group-finance/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("marketplace_commission_balances", response.data)
        self.assertIsInstance(response.data["marketplace_commission_balances"], list)


class GroupFinanceGeneralLedgerTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="ledger-staff", email="ledger-staff@example.test",
            password="strong-test-password",
        )
        self.customer = User.objects.create_user(
            username="ledger-customer", email="ledger-customer@example.test",
            password="strong-test-password",
        )
        from .models import LedgerAccount
        self.cash = LedgerAccount.objects.create(
            code="1000-CASH", name="Cash and bank", account_type="asset",
            normal_balance="debit",
        )
        self.sales = LedgerAccount.objects.create(
            code="4000-SALES", name="Sales income", account_type="income",
            normal_balance="credit",
        )

    def journal_payload(self, debit="125000.00", credit="125000.00"):
        return {
            "reference": "ETG-JRN-2026-0001",
            "entry_date": "2026-12-25",
            "description": "Record a verified service receipt",
            "currency": "UGX",
            "lines": [
                {"account": self.cash.pk, "debit": debit, "credit": "0.00", "memo": "Cash received"},
                {"account": self.sales.pk, "debit": "0.00", "credit": credit, "memo": "Service income"},
            ],
        }

    def test_ledger_endpoints_are_staff_only(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/admin/group-finance/ledger/accounts/").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/group-finance/ledger/journals/").status_code, 403)

    def test_balanced_journal_can_be_posted_and_becomes_immutable(self):
        User = get_user_model()
        from .models import JournalEntry, JournalLine
        self.client.force_authenticate(self.staff)
        created = self.client.post(
            "/api/admin/group-finance/ledger/journals/", self.journal_payload(), format="json"
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["status"], "draft")
        poster = User.objects.create_user(
            username="ledger-independent-poster",
            email="ledger-independent-poster@example.test",
            password="strong-test-password", is_staff=True,
        )
        poster.groups.add(Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")[0])
        self.client.force_authenticate(poster)
        posted = self.client.post(
            f"/api/admin/group-finance/ledger/journals/{created.data['id']}/post/", {}, format="json"
        )
        self.assertEqual(posted.status_code, 200, posted.data)
        self.assertEqual(posted.data["status"], "posted")
        journal = JournalEntry.objects.get(pk=created.data["id"])
        self.assertEqual(journal.lines.count(), 2)
        self.assertTrue(FinanceAuditEvent.objects.filter(
            entity_type="journal", object_id=journal.pk, action="posted"
        ).exists())
        trial_balance = self.client.get("/api/admin/group-finance/ledger/trial-balance/")
        self.assertEqual(trial_balance.status_code, 200, trial_balance.data)
        self.assertEqual(trial_balance.data["totals_by_currency"], [{
            "currency": "UGX", "debits": "125000.00", "credits": "125000.00", "balanced": True,
        }])
        with self.assertRaises(Exception):
            journal.description = "Altered after posting"
            journal.save()
        with self.assertRaises(Exception):
            journal.delete()
        with self.assertRaises(Exception):
            journal.lines.first().delete()
        self.assertEqual(JournalLine.objects.filter(journal=journal).count(), 2)

    def test_manual_journal_requires_a_different_finance_poster(self):
        from .models import JournalEntry
        self.client.force_authenticate(self.staff)
        created = self.client.post(
            "/api/admin/group-finance/ledger/journals/",
            self.journal_payload(), format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        endpoint = f"/api/admin/group-finance/ledger/journals/{created.data['id']}/post/"
        self_post = self.client.post(endpoint, {}, format="json")
        self.assertEqual(self_post.status_code, 400, self_post.data)
        self.assertEqual(
            JournalEntry.objects.get(pk=created.data["id"]).status,
            JournalEntry.Status.DRAFT,
        )
        independent_poster = get_user_model().objects.create_superuser(
            username="ledger-independent-poster",
            email="ledger-independent-poster@example.test",
            password="strong-test-password",
        )
        self.client.force_authenticate(independent_poster)
        approved_post = self.client.post(endpoint, {}, format="json")
        self.assertEqual(approved_post.status_code, 200, approved_post.data)
        self.assertEqual(approved_post.data["status"], "posted")
        self.assertEqual(approved_post.data["posted_by"], independent_poster.pk)
        self.assertEqual(approved_post.data["posted_by_name"], independent_poster.username)

    def test_unbalanced_journal_stays_draft_and_cannot_be_posted(self):
        from .models import JournalEntry
        self.client.force_authenticate(self.staff)
        created = self.client.post(
            "/api/admin/group-finance/ledger/journals/",
            self.journal_payload(debit="125000.00", credit="120000.00"),
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        rejected = self.client.post(
            f"/api/admin/group-finance/ledger/journals/{created.data['id']}/post/", {}, format="json"
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(JournalEntry.objects.get(pk=created.data["id"]).status, "draft")
        self.assertFalse(FinanceAuditEvent.objects.filter(
            entity_type="journal", object_id=created.data["id"], action="posted"
        ).exists())

    def test_journal_lines_must_be_one_sided_and_positive(self):
        self.client.force_authenticate(self.staff)
        payload = self.journal_payload()
        payload["lines"][0]["debit"] = "0.00"
        payload["lines"][0]["credit"] = "0.00"
        response = self.client.post(
            "/api/admin/group-finance/ledger/journals/", payload, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_journal_model_rejects_non_ascii_currency_and_control_characters(self):
        from django.core.exceptions import ValidationError
        from .models import JournalEntry
        invalid_values = (
            {"currency": "UGÜ"},
            {"reference": "ETG\nJOURNAL"},
            {"description": "Service receipt\x7f"},
            {"description": "   "},
        )
        for index, changes in enumerate(invalid_values):
            with self.subTest(changes=changes):
                payload = {
                    "reference": f"ETG-INVALID-JOURNAL-{index}",
                    "entry_date": "2026-12-25",
                    "description": "Valid journal description",
                    "currency": "UGX",
                    "created_by": self.staff,
                    **changes,
                }
                with self.assertRaises(ValidationError):
                    JournalEntry.objects.create(**payload)

    def test_account_normal_balance_must_match_account_type(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/admin/group-finance/ledger/accounts/", {
            "code": "5000-COST", "name": "Operating expenses",
            "account_type": "expense", "normal_balance": "credit",
        }, format="json")
        self.assertEqual(response.status_code, 400)


class AutomaticLedgerPostingTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.actor = User.objects.create_superuser(
            username="ledger-auto-actor", email="ledger-auto@example.test",
            password="strong-test-password",
        )
        self.cash = LedgerAccount.objects.create(
            code="AUTO-CASH", name="Cash clearing", account_type="asset", normal_balance="debit"
        )
        self.income = LedgerAccount.objects.create(
            code="AUTO-INCOME", name="Operating income", account_type="income", normal_balance="credit"
        )
        LedgerPostingMap.objects.create(
            source_type="verified_income", debit_account=self.cash, credit_account=self.income
        )

    def test_verified_income_posts_one_balanced_journal_and_is_idempotent(self):
        from .models import IncomeRecord
        from .services import post_finance_source
        from django.utils import timezone
        division = BusinessDivision.objects.get(code="enock-shopping-center")
        record = IncomeRecord.objects.create(
            division=division, description="Verified contract receipt", amount="125000.00",
            currency="UGX", income_date="2026-12-25", source_reference="AUTO-SRC-1",
            evidence_reference="BANK-EVIDENCE-1", recorded_by=self.actor,
        )
        IncomeRecord.objects.filter(pk=record.pk).update(
            status="verified", verified_by=self.actor, verified_at=timezone.now()
        )
        record.refresh_from_db()
        first = post_finance_source("verified_income", record, self.actor)
        second = post_finance_source("verified_income", record, self.actor)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(JournalEntry.objects.filter(reference=f"AUTO-VERIFIED_INCOME-{record.pk}").count(), 1)
        self.assertEqual(first.status, JournalEntry.Status.POSTED)
        lines = list(JournalLine.objects.filter(journal=first))
        self.assertEqual(sum((line.debit for line in lines)), sum((line.credit for line in lines)))
        self.assertEqual(len(lines), 2)

    def test_unverified_income_cannot_be_posted(self):
        from .models import IncomeRecord
        from .services import post_finance_source
        from django.core.exceptions import ValidationError
        division = BusinessDivision.objects.get(code="enock-shopping-center")
        record = IncomeRecord.objects.create(
            division=division, description="Unverified receipt", amount="500.00",
            currency="UGX", income_date="2026-12-25", source_reference="AUTO-SRC-2",
            evidence_reference="BANK-EVIDENCE-2", recorded_by=self.actor,
        )
        with self.assertRaises(ValidationError):
            post_finance_source("verified_income", record, self.actor)



class LedgerReconciliationAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="ledger-audit-staff", email="ledger-audit@example.test",
            password="strong-test-password",
        )
        self.user = User.objects.create_user(
            username="ledger-audit-user", email="ledger-audit-user@example.test",
            password="strong-test-password",
        )

    def test_reconciliation_is_staff_only(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/admin/group-finance/ledger/reconciliation/")
        self.assertEqual(response.status_code, 403)

    def test_reconciliation_is_read_only_and_reports_currency_scoped_totals(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/group-finance/ledger/reconciliation/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["read_only"])
        self.assertEqual(response.data["summary"]["source_records_checked"], 0)
        self.assertEqual(response.data["discrepancies"], [])
        self.assertEqual(response.data["orphan_journals"], [])


class LedgerFinancialStatementAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="ledger-statements-staff", email="ledger-statements@example.test",
            password="strong-test-password",
        )
        self.customer = User.objects.create_user(
            username="ledger-statements-customer", email="ledger-statements-customer@example.test",
            password="strong-test-password",
        )
        from datetime import date
        self.cash = LedgerAccount.objects.create(
            code="STAT-CASH", name="Statement cash", account_type="asset", normal_balance="debit"
        )
        self.capital = LedgerAccount.objects.create(
            code="STAT-CAPITAL", name="Statement capital", account_type="equity", normal_balance="credit"
        )
        self.sales = LedgerAccount.objects.create(
            code="STAT-SALES", name="Statement sales", account_type="income", normal_balance="credit"
        )
        self.costs = LedgerAccount.objects.create(
            code="STAT-COSTS", name="Statement costs", account_type="expense", normal_balance="debit"
        )
        self.journal = JournalEntry.objects.create(
            reference="STATEMENT-OPENING", entry_date=date(2026, 1, 10),
            description="Statement test journal", currency="UGX", created_by=self.staff,
        )
        JournalLine.objects.create(journal=self.journal, account=self.cash, debit="1000.00")
        JournalLine.objects.create(journal=self.journal, account=self.capital, credit="1000.00")
        from .services import post_journal_entry
        post_journal_entry(self.journal.pk, self.staff)
        self.sales_journal = JournalEntry.objects.create(
            reference="STATEMENT-SALES", entry_date=date(2026, 2, 10),
            description="Statement sales journal", currency="UGX", created_by=self.staff,
        )
        JournalLine.objects.create(journal=self.sales_journal, account=self.cash, debit="500.00")
        JournalLine.objects.create(journal=self.sales_journal, account=self.sales, credit="500.00")
        post_journal_entry(self.sales_journal.pk, self.staff)
        self.cost_journal = JournalEntry.objects.create(
            reference="STATEMENT-COSTS", entry_date=date(2026, 2, 12),
            description="Statement cost journal", currency="UGX", created_by=self.staff,
        )
        JournalLine.objects.create(journal=self.cost_journal, account=self.costs, debit="200.00")
        JournalLine.objects.create(journal=self.cost_journal, account=self.cash, credit="200.00")
        post_journal_entry(self.cost_journal.pk, self.staff)

    def test_profit_and_loss_reports_posted_entries_by_period(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/group-finance/ledger/profit-and-loss/?start_date=2026-02-01&end_date=2026-02-28")
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data["summary_by_currency"][0]
        self.assertEqual(row["revenue"], "500.00")
        self.assertEqual(row["expenses"], "200.00")
        self.assertEqual(row["net_profit"], "300.00")

    def test_balance_sheet_includes_unclosed_earnings_and_balances(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/group-finance/ledger/balance-sheet/?as_of=2026-02-28")
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data["summary_by_currency"][0]
        self.assertEqual(row["assets"], "1300.00")
        self.assertEqual(row["recorded_equity"], "1000.00")
        self.assertEqual(row["unclosed_earnings"], "300.00")
        self.assertTrue(row["balanced"])

    def test_statement_endpoints_are_staff_only(self):
        self.client.force_authenticate(self.customer)
        for path in (
            "/api/admin/group-finance/ledger/profit-and-loss/",
            "/api/admin/group-finance/ledger/balance-sheet/",
        ):
            self.assertEqual(self.client.get(path).status_code, 403)

    def test_invalid_statement_dates_are_rejected(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/group-finance/ledger/profit-and-loss/?start_date=2026-03-01&end_date=2026-02-01")
        self.assertEqual(response.status_code, 400)


class AccountingPeriodCloseTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_superuser(
            username="period-close-staff", email="period-close-staff@example.test",
            password="strong-test-password",
        )
        self.customer = User.objects.create_user(
            username="period-close-customer", email="period-close-customer@example.test",
            password="strong-test-password",
        )
        self.cash = LedgerAccount.objects.create(
            code="PERIOD-CASH", name="Period cash", account_type="asset", normal_balance="debit",
        )
        self.sales = LedgerAccount.objects.create(
            code="PERIOD-SALES", name="Period income", account_type="income", normal_balance="credit",
        )
        self.expenses = LedgerAccount.objects.create(
            code="PERIOD-EXP", name="Period expense", account_type="expense", normal_balance="debit",
        )
        self.retained = LedgerAccount.objects.create(
            code="PERIOD-RE", name="Retained earnings", account_type="equity", normal_balance="credit",
        )
        from .models import AccountingPeriod
        self.period = AccountingPeriod.objects.create(
            code="FY26-FEB", name="February 2026", start_date="2026-02-01",
            end_date="2026-02-28", created_by=self.staff,
        )
        from .services import post_journal_entry
        self.sales_journal = JournalEntry.objects.create(
            reference="PERIOD-SALES-1", entry_date="2026-02-10",
            description="Period income", currency="UGX", created_by=self.staff,
        )
        JournalLine.objects.create(journal=self.sales_journal, account=self.cash, debit="500.00")
        JournalLine.objects.create(journal=self.sales_journal, account=self.sales, credit="500.00")
        post_journal_entry(self.sales_journal.pk, self.staff)
        self.expense_journal = JournalEntry.objects.create(
            reference="PERIOD-EXP-1", entry_date="2026-02-12",
            description="Period expenses", currency="UGX", created_by=self.staff,
        )
        JournalLine.objects.create(journal=self.expense_journal, account=self.expenses, debit="200.00")
        JournalLine.objects.create(journal=self.expense_journal, account=self.cash, credit="200.00")
        post_journal_entry(self.expense_journal.pk, self.staff)

    def test_close_posts_balanced_currency_specific_retained_earnings_journal(self):
        from .services import close_accounting_period
        period, references = close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        self.assertEqual(period.status, "closed")
        self.assertEqual(period.closed_by, self.staff)
        self.assertEqual(len(references), 1)
        closing = JournalEntry.objects.get(reference=references[0])
        self.assertEqual(closing.status, "posted")
        self.assertEqual(closing.currency, "UGX")
        lines = list(closing.lines.select_related("account"))
        self.assertEqual(sum((line.debit for line in lines), Decimal("0.00")), Decimal("500.00"))
        self.assertEqual(sum((line.credit for line in lines), Decimal("0.00")), Decimal("500.00"))
        retained_line = next(line for line in lines if line.account_id == self.retained.pk)
        self.assertEqual(retained_line.credit, Decimal("300.00"))
        self.assertTrue(FinanceAuditEvent.objects.filter(
            entity_type="accounting_period", object_id=period.pk, action="closed",
        ).exists())

    def test_posting_into_closed_period_is_rejected(self):
        from django.core.exceptions import ValidationError
        from .services import close_accounting_period, post_journal_entry
        close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        draft = JournalEntry(
            reference="PERIOD-LATE-POST", entry_date="2026-02-20",
            description="Late posting", currency="UGX", created_by=self.staff,
        )
        JournalEntry.objects.bulk_create([draft])
        draft.refresh_from_db()
        JournalLine.objects.bulk_create([
            JournalLine(journal=draft, account=self.cash, debit="10.00"),
            JournalLine(journal=draft, account=self.sales, credit="10.00"),
        ])
        with self.assertRaises(ValidationError):
            post_journal_entry(draft.pk, self.staff)
        draft.refresh_from_db()
        self.assertEqual(draft.status, "draft")

    def test_model_rejects_new_draft_journal_in_closed_period(self):
        from django.core.exceptions import ValidationError
        from .services import close_accounting_period
        close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        with self.assertRaises(ValidationError):
            JournalEntry.objects.create(
                reference="PERIOD-NEW-DRAFT", entry_date="2026-02-21",
                description="Should be blocked", currency="UGX", created_by=self.staff,
            )

    def test_draft_journal_cannot_be_moved_into_closed_period(self):
        from django.core.exceptions import ValidationError
        from .services import close_accounting_period
        journal = JournalEntry.objects.create(
            reference="PERIOD-MOVE-CLOSED", entry_date="2026-03-05",
            description="Draft outside the period", currency="UGX", created_by=self.staff,
        )
        close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        journal.entry_date = "2026-02-20"
        with self.assertRaises(ValidationError):
            journal.save()
        journal.refresh_from_db()
        self.assertEqual(str(journal.entry_date), "2026-03-05")
        self.assertEqual(journal.status, "draft")

    def test_close_is_blocked_when_period_contains_draft_journals(self):
        from django.core.exceptions import ValidationError
        from .services import close_accounting_period
        JournalEntry.objects.create(
            reference="PERIOD-UNPOSTED", entry_date="2026-02-22",
            description="Unposted work", currency="UGX", created_by=self.staff,
        )
        with self.assertRaises(ValidationError):
            close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        self.period.refresh_from_db()
        self.assertEqual(self.period.status, "open")

    def test_inactive_staff_cannot_close_accounting_period(self):
        from django.core.exceptions import ValidationError
        from .services import close_accounting_period
        inactive = get_user_model().objects.create_user(
            username="period-close-inactive",
            email="period-close-inactive@example.test",
            password="strong-test-password",
            is_staff=True,
            is_active=False,
        )
        with self.assertRaisesMessage(
            ValidationError,
            "Only active, authenticated Finance staff can close an accounting period.",
        ):
            close_accounting_period(self.period.pk, inactive, self.retained.pk)
        self.period.refresh_from_db()
        self.assertEqual(self.period.status, "open")
        self.assertIsNone(self.period.closed_by_id)
        self.assertFalse(FinanceAuditEvent.objects.filter(
            entity_type="accounting_period", object_id=self.period.pk, action="closed",
        ).exists())

    def test_close_api_and_period_listing_are_staff_only(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/admin/group-finance/ledger/periods/").status_code, 403)
        self.assertEqual(self.client.post(
            f"/api/admin/group-finance/ledger/periods/{self.period.pk}/close/",
            {"retained_earnings_account": self.retained.pk}, format="json",
        ).status_code, 403)

    def test_staff_can_create_non_overlapping_period(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/admin/group-finance/ledger/periods/", {
            "code": "FY26-MAR", "name": "March 2026",
            "start_date": "2026-03-01", "end_date": "2026-03-31",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        overlap = self.client.post("/api/admin/group-finance/ledger/periods/", {
            "code": "FY26-FEB-2", "name": "Overlapping period",
            "start_date": "2026-02-15", "end_date": "2026-03-15",
        }, format="json")
        self.assertEqual(overlap.status_code, 400)


    def test_zero_net_result_still_closes_each_income_and_expense_account(self):
        from .services import close_accounting_period, post_journal_entry
        extra_cost = JournalEntry.objects.create(
            reference="PERIOD-EXP-2", entry_date="2026-02-14",
            description="Additional period expense", currency="UGX", created_by=self.staff,
        )
        JournalLine.objects.create(journal=extra_cost, account=self.expenses, debit="300.00")
        JournalLine.objects.create(journal=extra_cost, account=self.cash, credit="300.00")
        post_journal_entry(extra_cost.pk, self.staff)
        period, references = close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        self.assertEqual(len(references), 1)
        closing = JournalEntry.objects.get(reference=references[0])
        self.assertEqual(closing.lines.count(), 2)
        self.assertFalse(closing.lines.filter(account=self.retained).exists())
        self.assertEqual(sum((line.debit for line in closing.lines.all()), Decimal("0.00")), Decimal("500.00"))
        self.assertEqual(sum((line.credit for line in closing.lines.all()), Decimal("0.00")), Decimal("500.00"))


    def test_closed_period_is_immutable(self):
        from django.core.exceptions import ValidationError
        from .services import close_accounting_period
        period, _ = close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        period.name = "Altered after close"
        with self.assertRaises(ValidationError):
            period.save()

    def test_close_api_rejects_invalid_retained_account_identifier(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            f"/api/admin/group-finance/ledger/periods/{self.period.pk}/close/",
            {"retained_earnings_account": "not-an-id"}, format="json",
        )
        self.assertEqual(response.status_code, 400)


    def test_period_close_keeps_currencies_separate_and_transfers_loss(self):
        from .services import close_accounting_period, post_journal_entry
        usd_income = JournalEntry.objects.create(
            reference="PERIOD-USD-INCOME", entry_date="2026-02-15",
            description="USD income", currency="USD", created_by=self.staff,
        )
        JournalLine.objects.create(journal=usd_income, account=self.cash, debit="100.00")
        JournalLine.objects.create(journal=usd_income, account=self.sales, credit="100.00")
        post_journal_entry(usd_income.pk, self.staff)
        usd_expense = JournalEntry.objects.create(
            reference="PERIOD-USD-EXPENSE", entry_date="2026-02-16",
            description="USD expense", currency="USD", created_by=self.staff,
        )
        JournalLine.objects.create(journal=usd_expense, account=self.expenses, debit="150.00")
        JournalLine.objects.create(journal=usd_expense, account=self.cash, credit="150.00")
        post_journal_entry(usd_expense.pk, self.staff)
        _, references = close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        self.assertEqual(len(references), 2)
        usd_close = JournalEntry.objects.get(reference__endswith="-USD")
        self.assertEqual(usd_close.currency, "USD")
        loss_transfer = usd_close.lines.get(account=self.retained)
        self.assertEqual(loss_transfer.debit, Decimal("50.00"))
        self.assertEqual(loss_transfer.credit, Decimal("0.00"))
        currencies = set(JournalEntry.objects.filter(reference__startswith="ETG-CLOSE-").values_list("currency", flat=True))
        self.assertEqual(currencies, {"UGX", "USD"})


    def test_closed_period_keeps_profit_and_loss_visible_and_updates_balance_sheet(self):
        from .services import close_accounting_period
        close_accounting_period(self.period.pk, self.staff, self.retained.pk)
        self.client.force_authenticate(self.staff)
        pnl = self.client.get(
            "/api/admin/group-finance/ledger/profit-and-loss/?start_date=2026-02-01&end_date=2026-02-28"
        )
        self.assertEqual(pnl.status_code, 200, pnl.data)
        pnl_row = next(row for row in pnl.data["summary_by_currency"] if row["currency"] == "UGX")
        self.assertEqual(pnl_row["revenue"], "500.00")
        self.assertEqual(pnl_row["expenses"], "200.00")
        self.assertEqual(pnl_row["net_profit"], "300.00")
        balance = self.client.get("/api/admin/group-finance/ledger/balance-sheet/?as_of=2026-02-28")
        self.assertEqual(balance.status_code, 200, balance.data)
        balance_row = next(row for row in balance.data["summary_by_currency"] if row["currency"] == "UGX")
        self.assertEqual(balance_row["assets"], "300.00")
        self.assertEqual(balance_row["recorded_equity"], "300.00")
        self.assertEqual(balance_row["unclosed_earnings"], "0.00")
        self.assertTrue(balance_row["balanced"])


    def test_accounting_period_definition_cannot_be_edited_or_deleted_after_journals_exist(self):
        from django.core.exceptions import ValidationError
        period = self.period
        period.name = "Renamed period"
        with self.assertRaises(ValidationError):
            period.save()
        with self.assertRaises(ValidationError):
            self.period.delete()


    def test_staff_can_close_period_through_api(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            f"/api/admin/group-finance/ledger/periods/{self.period.pk}/close/",
            {"retained_earnings_account": self.retained.pk}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "closed")
        self.assertTrue(response.data["closing_journals"])
        self.period.refresh_from_db()
        self.assertEqual(self.period.status, "closed")



class FinanceOperationsQueueTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(
            username="finance-queue-viewer", email="finance-queue-viewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.viewer.groups.add(Group.objects.create(name="ETG:DIVISION:finance:viewer"))
        self.unscoped = User.objects.create_user(
            username="finance-queue-unscoped", email="finance-queue-unscoped@example.test",
            password="strong-test-password", is_staff=True,
        )
        from sellers.models import SellerProfile, SellerPayout
        self.seller_user = User.objects.create_user(
            username="finance-queue-seller", email="finance-queue-seller@example.test",
            password="strong-test-password",
        )
        seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Queue Test Store", store_slug="queue-test-store"
        )
        self.payout = SellerPayout.objects.create(
            seller=seller, amount="125000.00", currency="UGX",
            payout_method="mobile_money", destination_reference="MASKED-1234",
            idempotency_key="finance-queue-payout-test",
        )

    def test_unscoped_staff_cannot_read_finance_operations_queues(self):
        self.client.force_authenticate(self.unscoped)
        response = self.client.get("/api/admin/group-finance/operations/queues/")
        self.assertEqual(response.status_code, 403)

    def test_finance_viewer_can_read_combined_queue_and_currency_totals(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get("/api/admin/group-finance/operations/queues/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["read_only"])
        self.assertEqual(len(response.data["seller_payouts"]), 1)
        payout = response.data["seller_payouts"][0]
        self.assertEqual(payout["amount"], "125000.00")
        self.assertEqual(payout["currency"], "UGX")
        self.assertNotIn("destination_reference", payout)
        self.assertEqual(
            response.data["payout_totals_by_currency_and_status"][0]["amount"],
            "125000.00",
        )

    def test_queue_is_read_only_and_rejects_invalid_limit(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(
            "/api/admin/group-finance/operations/queues/", {}, format="json"
        )
        # The Finance viewer permission rejects write methods before method dispatch.
        self.assertEqual(response.status_code, 403)
        response = self.client.get(
            "/api/admin/group-finance/operations/queues/?limit=500"
        )
        self.assertEqual(response.status_code, 400)


class FinanceSellerPayoutWorkflowTests(APITestCase):
    def setUp(self):
        from sellers.models import SellerProfile, SellerPayout, SellerPayoutEvent, SellerPayoutDestination

        User = get_user_model()
        self.seller_user = User.objects.create_user(
            username="payout-workflow-seller", email="payout-workflow-seller@example.test"
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Payout Workflow Store",
            store_slug="payout-workflow-store",
        )
        self.viewer = User.objects.create_user(
            username="payout-workflow-viewer", email="payout-workflow-viewer@example.test",
            is_staff=True,
        )
        self.reviewer = User.objects.create_user(
            username="payout-workflow-reviewer", email="payout-workflow-reviewer@example.test",
            is_staff=True,
        )
        self.settler = User.objects.create_user(
            username="payout-workflow-settler", email="payout-workflow-settler@example.test",
            is_staff=True,
        )
        viewer_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:viewer")
        supervisor_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")
        self.viewer.groups.add(viewer_group)
        self.reviewer.groups.add(supervisor_group)
        self.settler.groups.add(supervisor_group)
        verifier = User.objects.create_user(
            username="payout-workflow-destination-verifier",
            email="payout-workflow-destination-verifier@example.test",
        )
        from django.utils import timezone
        destination = SellerPayoutDestination.objects.create(
            seller=self.seller,
            method=SellerPayoutDestination.Method.MOBILE_MONEY,
            provider_name="MTN MoMo",
            masked_destination="MASKED-5678",
            provider_recipient_reference="PROVIDER-PAYOUT-WORKFLOW-RECIPIENT",
            status=SellerPayoutDestination.Status.VERIFIED,
            verification_evidence_reference="DESTINATION-CHECK-WORKFLOW",
            verified_by=verifier,
            verified_at=timezone.now(),
        )
        self.payout = SellerPayout.objects.create(
            seller=self.seller, amount="100.00", currency="UGX",
            payout_method="mobile_money", destination_reference="MASKED-5678",
            destination_verified_at=destination.verified_at,
            idempotency_key="payout-workflow-idempotency",
        )
        self.SellerPayoutEvent = SellerPayoutEvent

    def test_finance_viewer_cannot_review_seller_payout(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_malformed_seller_payout_review_inputs_leave_request_pending(self):
        self.client.force_authenticate(self.reviewer)
        endpoint = f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/"
        for payload in (
            {"decision": [], "note": "Invalid decision type."},
            {"decision": "cancel", "note": ["not", "plain", "text"]},
            {"decision": None, "note": "Invalid decision type."},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(endpoint, payload, format="json")
                self.assertEqual(response.status_code, 400, response.data)
                self.payout.refresh_from_db()
                self.assertEqual(self.payout.status, "pending")
                self.assertIsNone(self.payout.reviewed_by_id)
                self.assertFalse(self.SellerPayoutEvent.objects.filter(
                    payout=self.payout
                ).exists())
                self.assertFalse(FinanceAuditEvent.objects.filter(
                    entity_type="seller_payout", object_id=self.payout.pk
                ).exists())

    def test_supervisor_review_creates_append_only_event_and_finance_audit(self):
        self.client.force_authenticate(self.reviewer)
        response = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/",
            {"decision": "approve", "note": "Seller balance checked."}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, "processing")
        self.assertEqual(self.payout.reviewed_by, self.reviewer)
        event = self.SellerPayoutEvent.objects.get(payout=self.payout)
        self.assertEqual(event.previous_status, "pending")
        self.assertEqual(event.new_status, "processing")
        self.assertEqual(event.actor, self.reviewer)
        self.assertEqual(FinanceAuditEvent.objects.filter(
            entity_type="seller_payout", object_id=self.payout.pk,
            action="approved_for_processing",
        ).count(), 1)

    def test_settlement_requires_all_evidence_and_separate_settler(self):
        self.client.force_authenticate(self.reviewer)
        reviewed = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)

        missing = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/settle/",
            {"provider_reference": "BANK-PAYOUT-001"},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, "processing")

        same_person = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/settle/",
            {
                "provider_reference": "BANK-PAYOUT-001",
                "evidence_reference": "STATEMENT-ROW-001",
                "refund_reconciliation_reference": "REFUND-CHECK-001",
            }, format="json",
        )
        self.assertEqual(same_person.status_code, 400)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, "processing")

    def test_malformed_seller_settlement_references_cannot_mark_payout_paid(self):
        self.client.force_authenticate(self.reviewer)
        reviewed = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.client.force_authenticate(self.settler)
        endpoint = f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/settle/"
        malformed = (
            {"provider_reference": [], "evidence_reference": "STATEMENT-1",
             "refund_reconciliation_reference": "REFUND-CHECK-1"},
            {"provider_reference": "BANK-1", "evidence_reference": None,
             "refund_reconciliation_reference": "REFUND-CHECK-1"},
            {"provider_reference": "BANK-1", "evidence_reference": "STATEMENT-1",
             "refund_reconciliation_reference": ["not", "text"]},
        )
        for payload in malformed:
            with self.subTest(payload=payload):
                response = self.client.post(endpoint, payload, format="json")
                self.assertEqual(response.status_code, 400, response.data)
                self.payout.refresh_from_db()
                self.assertEqual(self.payout.status, "processing")
                self.assertEqual(self.payout.provider_reference, "")
                self.assertEqual(self.payout.settlement_evidence_reference, "")
                self.assertIsNone(self.payout.settled_by)
                self.assertFalse(FinanceAuditEvent.objects.filter(
                    entity_type="seller_payout", object_id=self.payout.pk,
                    action="provider_payment_confirmed",
                ).exists())

    def test_oversized_or_control_character_seller_evidence_is_rejected(self):
        self.client.force_authenticate(self.reviewer)
        reviewed = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.client.force_authenticate(self.settler)
        endpoint = f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/settle/"
        valid = {
            "provider_reference": "BANK-REFERENCE-VALID",
            "evidence_reference": "STATEMENT-ROW-VALID",
            "refund_reconciliation_reference": "REFUND-CHECK-VALID",
        }
        invalid_payloads = (
            {**valid, "provider_reference": "P" * 181},
            {**valid, "evidence_reference": "STATEMENT\nROW"},
            {**valid, "refund_reconciliation_reference": "REFUND\x7fCHECK"},
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post(endpoint, payload, format="json")
                self.assertEqual(response.status_code, 400, response.data)
                self.payout.refresh_from_db()
                self.assertEqual(self.payout.status, "processing")
                self.assertEqual(self.payout.provider_reference, "")
                self.assertIsNone(self.payout.settled_by)

    def test_failed_ledger_reconciliation_rolls_back_paid_status_and_evidence(self):
        self.client.force_authenticate(self.reviewer)
        reviewed = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.client.force_authenticate(self.settler)
        response = self.client.post(
            f"/api/admin/group-finance/seller-payouts/{self.payout.pk}/settle/",
            {
                "provider_reference": "BANK-PAYOUT-ROLLBACK-001",
                "evidence_reference": "STATEMENT-ROW-ROLLBACK-001",
                "refund_reconciliation_reference": "REFUND-CHECK-ROLLBACK-001",
            }, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, "processing")
        self.assertEqual(self.payout.provider_reference, "")
        self.assertEqual(self.payout.settlement_evidence_reference, "")
        self.assertIsNone(self.payout.settled_by)
        self.assertFalse(FinanceAuditEvent.objects.filter(
            entity_type="seller_payout", object_id=self.payout.pk,
            action="provider_payment_confirmed",
        ).exists())

class DeliveryFeeLedgerRecognitionTests(APITestCase):
    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        from orders.models import Order
        from sellers.models import SellerProfile
        from shipping.models import (
            CustomerDeliveryLocation, DeliveryQuote, DeliveryTariff, OrderDeliveryLeg,
        )

        User = get_user_model()
        self.actor = User.objects.create_superuser(
            username="delivery-ledger-owner",
            email="delivery-ledger-owner@example.test",
            password="strong-test-password",
        )
        self.user = User.objects.create_user(
            username="delivery-ledger-unauthorised",
            email="delivery-ledger-unauthorised@example.test",
            password="strong-test-password",
        )
        self.reviewer = User.objects.create_user(
            username="delivery-ledger-reviewer",
            email="delivery-ledger-reviewer@example.test",
            password="strong-test-password",
            is_staff=True,
        )
        self.staff = self.reviewer
        finance_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")
        self.reviewer.groups.add(finance_group)
        self.customer = User.objects.create_user(
            username="delivery-ledger-customer",
            email="delivery-ledger-customer@example.test",
            password="strong-test-password",
        )
        self.seller_user = User.objects.create_user(
            username="delivery-ledger-seller",
            email="delivery-ledger-seller@example.test",
            password="strong-test-password",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Delivery Ledger Store",
            store_slug="delivery-ledger-store",
            status=SellerProfile.Status.VERIFIED,
            store_address="Kampala",
            store_latitude="0.300000",
            store_longitude="32.500000",
            store_location_verified=True,
            store_location_verified_at=timezone.now(),
            store_location_verified_by=self.actor,
        )
        location = CustomerDeliveryLocation.objects.create(
            user=self.customer, label="Home", address="Kampala",
            latitude="0.400000", longitude="32.600000", gps_consent=True,
        )
        tariff = DeliveryTariff.objects.create(
            name="Delivery ledger tariff", currency="UGX", max_service_distance_km="100.000", active=True,
        )
        self.order = Order.objects.create(
            user=self.customer, currency="UGX", subtotal="100000.00",
            shipping_fee="3500.00", total="103500.00",
            shipping_address="Kampala", shipping_country="Uganda",
            payment_method="mtn_momo", status=Order.Status.PAID,
        )
        quote = DeliveryQuote.objects.create(
            customer=self.customer, seller=self.seller, delivery_location=location,
            tariff=tariff,
            origin_latitude="0.300000", origin_longitude="32.500000",
            destination_latitude="0.400000", destination_longitude="32.600000",
            distance_km="5.000", duration_seconds=900, currency="UGX",
            base_fee_snapshot="1000.00", rate_per_km_snapshot="500.00",
            minimum_fee_snapshot="2000.00", fee="3500.00",
            routing_provider="test",
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        OrderDeliveryLeg.objects.create(
            order=self.order, seller=self.seller, quote=quote,
            currency="UGX", distance_km="5.000", fee="3500.00",
        )

    def create_delivery_map(self):
        from .models import DeliveryFeePostingMap
        clearing = LedgerAccount.objects.create(
            code="TEST-DELIVERY-CLEARING", name="Delivery clearing",
            account_type="asset", normal_balance="debit",
        )
        income = LedgerAccount.objects.create(
            code="TEST-DELIVERY-INCOME", name="Delivery income",
            account_type="income", normal_balance="credit",
        )
        return DeliveryFeePostingMap.objects.create(
            clearing_asset_account=clearing,
            delivery_income_account=income,
        )

    def test_confirmed_delivery_fee_posts_balanced_journal_once(self):
        from .services import post_marketplace_delivery_fee_entry
        self.create_delivery_map()
        journal = post_marketplace_delivery_fee_entry(self.order, self.actor)
        self.assertEqual(journal.status, JournalEntry.Status.POSTED)
        self.assertEqual(journal.reference, f"AUTO-DELIVERY-FEE-ORDER-{self.order.pk}")
        lines = list(JournalLine.objects.filter(journal=journal).order_by("debit", "credit"))
        self.assertEqual(len(lines), 2)
        self.assertEqual(sum((line.debit for line in lines), Decimal("0.00")), Decimal("3500.00"))
        self.assertEqual(sum((line.credit for line in lines), Decimal("0.00")), Decimal("3500.00"))
        second = post_marketplace_delivery_fee_entry(self.order, self.actor)
        self.assertEqual(second.pk, journal.pk)
        self.assertEqual(JournalEntry.objects.filter(reference=journal.reference).count(), 1)

    def test_missing_delivery_map_is_a_finance_exception_not_a_false_posting(self):
        from django.core.exceptions import ValidationError
        from .services import post_marketplace_delivery_fee_entry
        with self.assertRaisesMessage(ValidationError, "No active ETG delivery fee posting map"):
            post_marketplace_delivery_fee_entry(self.order, self.actor)
        self.assertFalse(JournalEntry.objects.filter(
            reference=f"AUTO-DELIVERY-FEE-ORDER-{self.order.pk}"
        ).exists())



    def test_seller_settlement_readiness_requires_finance_supervisor(self):
        self.client.force_authenticate(self.user)
        denied = self.client.get("/api/admin/group-finance/seller-settlement-readiness/")
        self.assertEqual(denied.status_code, 403)
        self.client.force_authenticate(self.reviewer)
        allowed = self.client.get("/api/admin/group-finance/seller-settlement-readiness/")
        self.assertEqual(allowed.status_code, 200, allowed.data)

    def test_seller_settlement_readiness_rejects_large_limit(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/group-finance/seller-settlement-readiness/?limit=201")
        self.assertEqual(response.status_code, 400)


class DeliveryCostDiscoveryReportTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(
            username="delivery-discovery-viewer",
            email="delivery-discovery-viewer@example.test",
            password="strong-test-password",
        )
        self.owner = User.objects.create_superuser(
            username="delivery-discovery-owner",
            email="delivery-discovery-owner@example.test",
            password="strong-test-password",
        )

    def test_discovery_report_requires_finance_access(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get("/api/admin/group-finance/delivery-cost-discovery/")
        self.assertEqual(response.status_code, 403)

    def test_owner_can_read_empty_discovery_report_without_mutations(self):
        from shipping.models import OrderDeliveryLeg, CourierEarning
        self.client.force_authenticate(self.owner)
        before_legs = OrderDeliveryLeg.objects.count()
        before_earnings = CourierEarning.objects.count()
        response = self.client.get("/api/admin/group-finance/delivery-cost-discovery/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["read_only"])
        self.assertEqual(response.data["delivery_legs"], [])
        self.assertEqual(response.data["courier_earnings"], [])
        self.assertEqual(OrderDeliveryLeg.objects.count(), before_legs)
        self.assertEqual(CourierEarning.objects.count(), before_earnings)

    def test_delivery_cost_allocation_queue_requires_finance_supervisor(self):
        from django.contrib.auth.models import Group
        supervisor = get_user_model().objects.create_user(
            username="delivery-allocation-supervisor", is_staff=True
        )
        supervisor.groups.add(Group.objects.create(name="ETG:DIVISION:finance:supervisor"))
        self.client.force_authenticate(supervisor)
        response = self.client.get("/api/admin/group-finance/delivery-cost-allocations/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["results"], [])

    def test_delivery_cost_allocation_decision_requires_finance_supervisor(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(
            "/api/admin/group-finance/delivery-cost-allocations/999/approve/",
            {"note": "Test decision."}, format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_discovery_report_rejects_unbounded_limit(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get("/api/admin/group-finance/delivery-cost-discovery/?limit=201")
        self.assertEqual(response.status_code, 400)


class FinanceCurrencyCodeValidationTests(APITestCase):
    def test_all_finance_currency_serializers_reject_non_ascii_letters(self):
        from rest_framework.exceptions import ValidationError
        from .serializers import (
            ExpenseSerializer, IncomeRecordSerializer, AssetRecordSerializer,
            AssetEventSerializer, JournalEntryWriteSerializer,
        )

        for serializer_class in (
            ExpenseSerializer, IncomeRecordSerializer, AssetRecordSerializer,
            AssetEventSerializer, JournalEntryWriteSerializer,
        ):
            with self.subTest(serializer=serializer_class.__name__):
                serializer = serializer_class()
                with self.assertRaises(ValidationError):
                    serializer.validate_currency("UGÜ")

    def test_all_finance_currency_serializers_normalize_valid_codes(self):
        from .serializers import (
            ExpenseSerializer, IncomeRecordSerializer, AssetRecordSerializer,
            AssetEventSerializer, JournalEntryWriteSerializer,
        )

        for serializer_class in (
            ExpenseSerializer, IncomeRecordSerializer, AssetRecordSerializer,
            AssetEventSerializer, JournalEntryWriteSerializer,
        ):
            with self.subTest(serializer=serializer_class.__name__):
                serializer = serializer_class()
                self.assertEqual(serializer.validate_currency(" ugx "), "UGX")


class FinanceReviewMalformedInputTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.recorder = User.objects.create_superuser(
            username="finance-malformed-recorder", email="finance-malformed-recorder@example.test",
            password="strong-test-password",
        )
        # Expense settlement validation uses independent maker/checker fixtures.
        self.staff = self.recorder
        self.payer = User.objects.create_user(
            username="finance-malformed-payer", email="finance-malformed-payer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.payer.groups.add(Group.objects.get_or_create(
            name="ETG:DIVISION:finance:supervisor"
        )[0])
        self.category = ExpenseCategory.objects.get(code="software-services")
        cash = LedgerAccount.objects.create(
            code="MALFORMED-TEST-CASH", name="Malformed test cash",
            account_type="asset", normal_balance="debit",
        )
        expense_account = LedgerAccount.objects.create(
            code="MALFORMED-TEST-EXP", name="Malformed test expense",
            account_type="expense", normal_balance="debit",
        )
        LedgerPostingMap.objects.create(
            source_type="paid_expense", debit_account=expense_account,
            credit_account=cash,
        )
        self.reviewer = User.objects.create_user(
            username="finance-malformed-reviewer", email="finance-malformed-reviewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.reviewer.groups.add(Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")[0])
        self.division = BusinessDivision.objects.get(code="enock-shopping-center")

    def create_expense(self):
        self.client.force_authenticate(self.staff)
        return self.client.post("/api/admin/group-finance/expenses/", {
            "division": self.division.pk,
            "category": self.category.pk,
            "description": "Malformed settlement validation test",
            "amount": "150000.00",
            "currency": "UGX",
            "expense_date": "2026-12-25",
        }, format="json")

    def test_income_review_rejects_malformed_decision_and_note_without_mutation(self):
        from .models import IncomeRecord
        record = IncomeRecord.objects.create(
            division=self.division, description="Malformed review test", amount="1000.00",
            currency="UGX", income_date="2026-12-25", source_reference="MALFORMED-INCOME-1",
            evidence_reference="BANK-EVIDENCE-1", recorded_by=self.recorder,
        )
        self.client.force_authenticate(self.reviewer)
        url = f"/api/admin/group-finance/income/{record.pk}/review/"
        for payload in (
            {"decision": []},
            {"decision": "reject", "verification_note": ["not", "text"]},
            {"decision": "reject", "verification_note": None},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(url, payload, format="json")
                self.assertEqual(response.status_code, 400)
                record.refresh_from_db()
                self.assertEqual(record.status, IncomeRecord.Status.RECORDED)
                self.assertIsNone(record.verified_by)
                self.assertFalse(FinanceAuditEvent.objects.filter(
                    entity_type="income", object_id=record.pk
                ).exists())

    def test_asset_event_review_rejects_malformed_decision_and_note_without_mutation(self):
        from .models import AssetEvent, AssetRecord
        asset = AssetRecord.objects.create(
            division=self.division, asset_tag="ETG-MALFORMED-01", asset_type="ICT equipment",
            name="Malformed review laptop", acquired_on="2026-12-25", acquisition_cost="1000.00",
            currency="UGX", condition="good", location="Office A", custodian_name="IT",
            source_reference="MALFORMED-ASSET-1", evidence_reference="ASSET-INVOICE-1",
            recorded_by=self.recorder,
        )
        event = AssetEvent.objects.create(
            asset=asset, event_type=AssetEvent.EventType.CUSTODY_TRANSFER,
            event_date="2026-12-25", description="Malformed review event",
            previous_custodian="IT", new_custodian="Support", previous_location="Office A",
            new_location="Office B", source_reference="MALFORMED-EVENT-1",
            evidence_reference="HANDOVER-EVIDENCE-1", submitted_by=self.recorder,
        )
        self.client.force_authenticate(self.reviewer)
        url = f"/api/admin/group-finance/asset-events/{event.pk}/review/"
        for payload in (
            {"decision": []},
            {"decision": "reject", "review_note": ["not", "text"]},
            {"decision": "reject", "review_note": None},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(url, payload, format="json")
                self.assertEqual(response.status_code, 400)
                event.refresh_from_db()
                self.assertEqual(event.status, AssetEvent.Status.PENDING)
                self.assertIsNone(event.reviewed_by)
                self.assertFalse(FinanceAuditEvent.objects.filter(
                    entity_type="asset_event", object_id=event.pk
                ).exists())


    def test_malformed_expense_settlement_references_do_not_change_approved_expense(self):
        response = self.create_expense()
        expense_id = response.data["id"]
        self.client.force_authenticate(self.reviewer)
        approved = self.client.post(
            f"/api/admin/group-finance/expenses/{expense_id}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.client.force_authenticate(self.payer)
        endpoint = f"/api/admin/group-finance/expenses/{expense_id}/settle/"
        for payload in (
            {"payment_reference": [], "evidence_reference": "RECEIPT-1"},
            {"payment_reference": "BANK-1", "evidence_reference": ["RECEIPT-1"]},
            {"payment_reference": None, "evidence_reference": "RECEIPT-1"},
        ):
            with self.subTest(payload=payload):
                result = self.client.post(endpoint, payload, format="json")
                self.assertEqual(result.status_code, 400, result.data)
                expense = Expense.objects.get(pk=expense_id)
                self.assertEqual(expense.status, Expense.Status.APPROVED)
                self.assertIsNone(expense.paid_by_id)
                self.assertEqual(expense.payment_reference, "")
                self.assertEqual(expense.evidence_reference, "")
                self.assertFalse(FinanceAuditEvent.objects.filter(
                    entity_type="expense", object_id=expense_id, action="paid"
                ).exists())
