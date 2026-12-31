from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import (
    EmployeePaymentProfile, FinanceAuditEvent, PayrollEvent, PayrollLine,
    PayrollRun, StaffCompensation,
)

User = get_user_model()


class ETGPayrollWorkflowTests(APITestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            username="payroll-creator", email="payroll-creator@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.approver = User.objects.create_user(
            username="payroll-approver", email="payroll-approver@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.payer = User.objects.create_user(
            username="payroll-payer", email="payroll-payer@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.employee = User.objects.create_user(
            username="etg-employee", email="etg-employee@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        staff_group = Group.objects.create(name="ETG:DIVISION:finance:staff")
        supervisor_group = Group.objects.create(name="ETG:DIVISION:finance:supervisor")
        self.creator.groups.add(staff_group)
        self.approver.groups.add(supervisor_group)
        self.payer.groups.add(supervisor_group)

    def _create_compensation(self):
        self.client.force_authenticate(self.creator)
        response = self.client.post(
            "/api/admin/group-finance/staff/compensation/",
            {
                "employee_id": self.employee.pk,
                "base_salary": "850000.00",
                "currency": "UGX",
                "effective_from": "2026-12-01",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return StaffCompensation.objects.get(pk=response.data["id"])

    def _verified_payment_profile(self, verifier=None):
        return EmployeePaymentProfile.objects.create(
            user=self.employee,
            method=EmployeePaymentProfile.Method.MTN_MOMO,
            masked_destination="+256 7XX XXX 123",
            provider_recipient_reference="recipient-test-001",
            is_verified=True,
            verified_by=verifier or self.approver,
            verified_at=timezone.now(),
        )

    def test_employee_can_submit_only_masked_payroll_destination(self):
        self.client.force_authenticate(self.employee)
        response = self.client.put(
            "/api/admin/group-finance/staff/payment-profile/",
            {"method": "mtn_momo", "masked_destination": "+256 7XX XXX 123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        profile = EmployeePaymentProfile.objects.get(user=self.employee)
        self.assertFalse(profile.is_verified)
        self.assertEqual(profile.provider_recipient_reference, "")

    def test_full_mobile_number_is_rejected_as_payroll_destination(self):
        self.client.force_authenticate(self.employee)
        response = self.client.put(
            "/api/admin/group-finance/staff/payment-profile/",
            {"method": "mtn_momo", "masked_destination": "+256700123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_payroll_destination_verification_rejects_malformed_reference(self):
        profile = EmployeePaymentProfile.objects.create(
            user=self.employee,
            method=EmployeePaymentProfile.Method.MTN_MOMO,
            masked_destination="+256 7XX XXX 123",
        )
        self.client.force_authenticate(self.approver)
        audit_before = FinanceAuditEvent.objects.count()
        invalid_references = [
            ["not", "text"],
            None,
            "",
            "R" * 181,
            "RECIPIENT\n001",
            "RECIPIENT\x7f001",
        ]
        for reference in invalid_references:
            with self.subTest(reference=repr(reference)):
                response = self.client.post(
                    f"/api/admin/group-finance/staff/payment-profiles/{self.employee.pk}/verify/",
                    {"provider_recipient_reference": reference},
                    format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
                profile.refresh_from_db()
                self.assertFalse(profile.is_verified)
                self.assertEqual(profile.provider_recipient_reference, "")
        self.assertEqual(FinanceAuditEvent.objects.count(), audit_before)

    def test_inactive_staff_cannot_verify_payroll_destination(self):
        inactive_verifier = User.objects.create_user(
            username="inactive-payroll-verifier",
            email="inactive-payroll-verifier@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_active=False,
        )
        with self.assertRaisesMessage(
            ValidationError,
            "Only an active ETG staff member can verify a payroll destination.",
        ):
            EmployeePaymentProfile.objects.create(
                user=self.employee,
                method=EmployeePaymentProfile.Method.MTN_MOMO,
                masked_destination="+256 7XX XXX 123",
                provider_recipient_reference="recipient-inactive-verifier",
                is_verified=True,
                verified_by=inactive_verifier,
                verified_at=timezone.now(),
            )
        self.assertFalse(
            EmployeePaymentProfile.objects.filter(
                provider_recipient_reference="recipient-inactive-verifier"
            ).exists()
        )

    def test_salary_terms_require_independent_approval(self):
        item = self._create_compensation()
        self.client.force_authenticate(self.creator)
        response = self.client.post(
            f"/api/admin/group-finance/staff/compensation/{item.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.approver)
        response = self.client.post(
            f"/api/admin/group-finance/staff/compensation/{item.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        item.refresh_from_db()
        self.assertEqual(item.approved_by_id, self.approver.pk)

    def test_payroll_requires_verified_destinations_and_separate_approver_and_payer(self):
        item = self._create_compensation()
        self.client.force_authenticate(self.approver)
        approved_comp = self.client.post(
            f"/api/admin/group-finance/staff/compensation/{item.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(approved_comp.status_code, 200, approved_comp.data)

        self.client.force_authenticate(self.creator)
        created = self.client.post(
            "/api/admin/group-finance/payroll/runs/",
            {
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "pay_date": "2027-01-05",
                "currency": "UGX",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        run_id = created.data["id"]

        self.client.force_authenticate(self.approver)
        blocked = self.client.post(
            f"/api/admin/group-finance/payroll/runs/{run_id}/approve/",
            {}, format="json",
        )
        self.assertEqual(blocked.status_code, 400)
        self._verified_payment_profile()
        approved = self.client.post(
            f"/api/admin/group-finance/payroll/runs/{run_id}/approve/",
            {}, format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        line_id = approved.data["lines"][0]["id"]

        self.client.force_authenticate(self.approver)
        self.assertEqual(self.client.post(
            f"/api/admin/group-finance/payroll/lines/{line_id}/settle/",
            {"payment_reference": "SALARY-001", "evidence_reference": "BANK-STATEMENT-001"},
            format="json",
        ).status_code, 403)

        self.client.force_authenticate(self.payer)
        settled = self.client.post(
            f"/api/admin/group-finance/payroll/lines/{line_id}/settle/",
            {"payment_reference": "SALARY-001", "evidence_reference": "BANK-STATEMENT-001"},
            format="json",
        )
        self.assertEqual(settled.status_code, 200, settled.data)
        run = PayrollRun.objects.get(pk=run_id)
        self.assertEqual(run.status, PayrollRun.Status.PAID)
        self.assertEqual(run.lines.get().status, PayrollLine.Status.PAID)

    def test_payroll_approval_rechecks_employee_is_active(self):
        from .payroll import approve_payroll_run

        compensation = self._create_compensation()
        self.client.force_authenticate(self.approver)
        approved_comp = self.client.post(
            f"/api/admin/group-finance/staff/compensation/{compensation.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(approved_comp.status_code, 200, approved_comp.data)

        self.client.force_authenticate(self.creator)
        created = self.client.post(
            "/api/admin/group-finance/payroll/runs/",
            {
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "pay_date": "2027-01-05",
                "currency": "UGX",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        run = PayrollRun.objects.get(pk=created.data["id"])
        self.employee.is_active = False
        self.employee.save(update_fields=["is_active"])
        payroll_events_before = PayrollEvent.objects.filter(run=run).count()
        audit_before = FinanceAuditEvent.objects.filter(
            entity_type="payroll_run", object_id=run.pk
        ).count()

        with self.assertRaisesMessage(
            ValidationError,
            "Payroll approval is blocked because one or more employees are no longer active ETG staff.",
        ):
            approve_payroll_run(run.pk, self.approver)

        run.refresh_from_db()
        self.assertEqual(run.status, PayrollRun.Status.DRAFT)
        self.assertIsNone(run.approved_by_id)
        self.assertEqual(PayrollEvent.objects.filter(run=run).count(), payroll_events_before)
        self.assertEqual(
            FinanceAuditEvent.objects.filter(
                entity_type="payroll_run", object_id=run.pk
            ).count(),
            audit_before,
        )

    def test_payroll_approval_rejects_destination_verified_by_inactive_staff(self):
        compensation = self._create_compensation()
        self.client.force_authenticate(self.approver)
        approved_comp = self.client.post(
            f"/api/admin/group-finance/staff/compensation/{compensation.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(approved_comp.status_code, 200, approved_comp.data)
        self.client.force_authenticate(self.creator)
        created = self.client.post(
            "/api/admin/group-finance/payroll/runs/",
            {
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "pay_date": "2027-01-05",
                "currency": "UGX",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        verifier = User.objects.create_user(
            username="payroll-destination-verifier",
            email="payroll-destination-verifier@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self._verified_payment_profile(verifier=verifier)
        verifier.is_active = False
        verifier.save(update_fields=["is_active"])
        run = PayrollRun.objects.get(pk=created.data["id"])
        with self.assertRaisesMessage(
            ValidationError,
            "Every employee must have a Finance-verified payout destination before payroll approval.",
        ):
            from .payroll import approve_payroll_run
            approve_payroll_run(run.pk, self.approver)
        run.refresh_from_db()
        self.assertEqual(run.status, PayrollRun.Status.DRAFT)
        self.assertIsNone(run.approved_by_id)

    def test_inactive_staff_cannot_be_added_to_new_payroll_line(self):
        from .models import PayrollRun
        inactive = User.objects.create_user(
            username="inactive-payroll-employee",
            email="inactive-payroll-employee@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_active=False,
        )
        run = PayrollRun.objects.create(
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            pay_date=date(2026, 12, 5),
            currency="UGX",
            created_by=self.creator,
        )
        with self.assertRaisesMessage(
            ValidationError,
            "New payroll lines can only be created for active ETG staff.",
        ):
            PayrollLine.objects.create(
                run=run,
                employee=inactive,
                gross_amount="500000.00",
                deductions="0.00",
                net_amount="500000.00",
                currency="UGX",
            )
        self.assertFalse(run.lines.exists())

    def test_payroll_settlement_rejects_malformed_evidence_without_side_effects(self):
        from decimal import Decimal
        from .payroll import settle_payroll_line

        run = PayrollRun.objects.create(
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 31),
            pay_date=date(2027, 1, 5),
            currency="UGX",
            created_by=self.creator,
            approved_by=self.approver,
            approved_at=timezone.now(),
            status=PayrollRun.Status.APPROVED,
            total_amount=Decimal("500000.00"),
        )
        line = PayrollLine.objects.create(
            run=run,
            employee=self.employee,
            gross_amount=Decimal("500000.00"),
            deductions=Decimal("0.00"),
            net_amount=Decimal("500000.00"),
            currency="UGX",
        )
        self._verified_payment_profile()
        invalid_pairs = [
            (["not", "text"], "EVIDENCE-001"),
            ("PAYMENT-001", None),
            ("P" * 181, "EVIDENCE-001"),
            ("PAYMENT-001", "E" * 181),
            ("PAYMENT\n001", "EVIDENCE-001"),
            ("PAYMENT-001", "EVIDENCE\x7f001"),
        ]
        payroll_events_before = PayrollEvent.objects.count()
        audit_events_before = FinanceAuditEvent.objects.count()

        for payment_reference, evidence_reference in invalid_pairs:
            with self.subTest(
                payment_reference=repr(payment_reference),
                evidence_reference=repr(evidence_reference),
            ):
                with self.assertRaises(ValidationError):
                    settle_payroll_line(
                        line_id=line.pk,
                        actor=self.payer,
                        payment_reference=payment_reference,
                        evidence_reference=evidence_reference,
                    )
                line.refresh_from_db()
                self.assertEqual(line.status, PayrollLine.Status.PENDING)
                self.assertEqual(line.payment_reference, "")
                self.assertEqual(line.evidence_reference, "")

        self.assertEqual(PayrollEvent.objects.count(), payroll_events_before)
        self.assertEqual(FinanceAuditEvent.objects.count(), audit_events_before)
        run.refresh_from_db()
        self.assertEqual(run.status, PayrollRun.Status.APPROVED)

    def test_inactive_staff_cannot_use_payroll_services(self):
        from .payroll import (
            approve_payroll_run, approve_staff_compensation,
            create_payroll_run, deactivate_staff_compensation,
            settle_payroll_line,
        )

        inactive_actor = User.objects.create_user(
            username="inactive-finance-actor",
            email="inactive-finance-actor@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_active=False,
        )
        run_count_before = PayrollRun.objects.count()

        calls = [
            lambda: approve_staff_compensation(999999, inactive_actor),
            lambda: create_payroll_run(
                period_start=date(2026, 12, 1),
                period_end=date(2026, 12, 31),
                pay_date=date(2027, 1, 5),
                currency="UGX",
                actor=inactive_actor,
            ),
            lambda: approve_payroll_run(999999, inactive_actor),
            lambda: settle_payroll_line(
                line_id=999999,
                actor=inactive_actor,
                payment_reference="PAYMENT-001",
                evidence_reference="EVIDENCE-001",
            ),
            lambda: deactivate_staff_compensation(999999, inactive_actor),
        ]
        for action in calls:
            with self.subTest(action=action):
                with self.assertRaisesMessage(
                    ValidationError,
                    "Only an active authenticated ETG staff member can perform payroll actions.",
                ):
                    action()

        self.assertEqual(PayrollRun.objects.count(), run_count_before)

    def test_salary_terms_for_inactive_employee_cannot_be_approved(self):
        from decimal import Decimal
        from .payroll import approve_staff_compensation

        inactive_employee = User.objects.create_user(
            username="inactive-compensation-employee",
            email="inactive-compensation-employee@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_active=False,
        )
        compensation = StaffCompensation.objects.create(
            employee=inactive_employee,
            base_salary=Decimal("600000.00"),
            currency="UGX",
            effective_from=date(2026, 12, 1),
            created_by=self.creator,
        )
        audit_before = FinanceAuditEvent.objects.count()

        with self.assertRaisesMessage(
            ValidationError,
            "Salary terms for inactive staff cannot be approved.",
        ):
            approve_staff_compensation(compensation.pk, self.approver)

        compensation.refresh_from_db()
        self.assertIsNone(compensation.approved_by_id)
        self.assertIsNone(compensation.approved_at)
        self.assertEqual(FinanceAuditEvent.objects.count(), audit_before)

    def test_creator_cannot_approve_own_salary_terms(self):
        from .payroll import approve_staff_compensation
        item = self._create_compensation()
        with self.assertRaises(ValidationError):
            approve_staff_compensation(item.pk, self.creator)
        item.refresh_from_db()
        self.assertIsNone(item.approved_by_id)

    def test_payroll_settlement_rejects_destination_verified_by_inactive_staff(self):
        from .payroll import approve_payroll_run, settle_payroll_line

        compensation = self._create_compensation()
        self.client.force_authenticate(self.approver)
        response = self.client.post(
            f"/api/admin/group-finance/staff/compensation/{compensation.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

        self.client.force_authenticate(self.creator)
        response = self.client.post(
            "/api/admin/group-finance/payroll/runs/",
            {
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "pay_date": "2027-01-05",
                "currency": "UGX",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        run = PayrollRun.objects.get(pk=response.data["id"])

        verifier = User.objects.create_user(
            username="settlement-destination-verifier",
            email="settlement-destination-verifier@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        self._verified_payment_profile(verifier=verifier)
        approve_payroll_run(run.pk, self.approver)
        line = run.lines.get()

        verifier.is_active = False
        verifier.save(update_fields=["is_active"])
        payroll_events_before = PayrollEvent.objects.filter(run=run).count()
        audit_before = FinanceAuditEvent.objects.filter(
            entity_type="payroll_line", object_id=line.pk
        ).count()

        with self.assertRaisesMessage(
            ValidationError,
            "Employee payout destination is not verified.",
        ):
            settle_payroll_line(
                line_id=line.pk,
                actor=self.payer,
                payment_reference="SALARY-INACTIVE-VERIFIER",
                evidence_reference="BANK-EVIDENCE-INACTIVE-VERIFIER",
            )

        line.refresh_from_db()
        run.refresh_from_db()
        self.assertEqual(line.status, PayrollLine.Status.PENDING)
        self.assertEqual(line.payment_reference, "")
        self.assertEqual(line.evidence_reference, "")
        self.assertIsNone(line.paid_by_id)
        self.assertEqual(run.status, PayrollRun.Status.APPROVED)
        self.assertEqual(PayrollEvent.objects.filter(run=run).count(), payroll_events_before)
        self.assertEqual(
            FinanceAuditEvent.objects.filter(
                entity_type="payroll_line", object_id=line.pk
            ).count(),
            audit_before,
        )

