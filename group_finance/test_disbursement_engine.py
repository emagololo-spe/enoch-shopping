from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from decimal import Decimal
from unittest.mock import patch
import uuid

from .disbursements import approve_disbursement_instruction, prepare_disbursement_instruction

from .models import DisbursementAttempt, DisbursementEvent, DisbursementInstruction


class DisbursementEngineModelTests(TestCase):
    def setUp(self):
        suffix = uuid.uuid4().hex
        self.actor = get_user_model().objects.create_user(
            username=f"finance-maker-{suffix}", email=f"finance-maker-{suffix}@example.test",
            password="test-password", is_staff=True
        )
        self.reviewer = get_user_model().objects.create_user(
            username=f"finance-reviewer-{suffix}", email=f"finance-reviewer-{suffix}@example.test",
            password="test-password", is_staff=True
        )
        self.instruction = DisbursementInstruction.objects.create(
            source_kind=DisbursementInstruction.SourceKind.PAYROLL_LINE,
            source_id=987,
            source_reference="payroll-line:987",
            amount="125000.00",
            currency="UGX",
            provider="mtn_momo",
            recipient_reference="opaque-recipient-123",
            recipient_masked="+256 7** *** 1234",
            recipient_verified_at=timezone.now(),
            idempotency_key="disbursement-test-key-987",
            created_by=self.actor,
        )

    def test_instruction_source_and_recipient_snapshot_is_immutable(self):
        self.instruction.amount = "1.00"
        with self.assertRaises(ValidationError):
            self.instruction.save()

    def test_instruction_creator_cannot_approve_own_instruction(self):
        self.instruction.status = DisbursementInstruction.Status.APPROVED
        self.instruction.approved_by = self.actor
        self.instruction.approved_at = timezone.now()
        with self.assertRaises(ValidationError):
            self.instruction.save()

    def test_attempt_can_be_resolved_once_but_never_resubmitted(self):
        attempt = DisbursementAttempt.objects.create(
            instruction=self.instruction,
            attempt_number=1,
            request_reference="request-987",
            request_fingerprint="a" * 64,
            started_by=self.actor,
        )
        attempt.outcome = DisbursementAttempt.Outcome.UNKNOWN
        attempt.resolved_at = timezone.now()
        attempt.safe_provider_status = "timeout_unknown"
        attempt.save()
        attempt.outcome = DisbursementAttempt.Outcome.SUBMITTED
        attempt.resolved_at = None
        with self.assertRaises(ValidationError):
            attempt.save()

    def test_event_rejects_unallowlisted_metadata(self):
        event = DisbursementEvent(
            instruction=self.instruction,
            action="prepared",
            actor=self.actor,
            safe_metadata={"access_token": "must-not-be-stored"},
        )
        with self.assertRaises(ValidationError):
            event.save()

    def test_event_is_append_only(self):
        event = DisbursementEvent.objects.create(
            instruction=self.instruction, action="prepared", actor=self.actor
        )
        event.detail = "edited"
        with self.assertRaises(ValidationError):
            event.save()


class DisbursementServiceTests(TestCase):
    def setUp(self):
        suffix = uuid.uuid4().hex
        self.maker = get_user_model().objects.create_user(
            username=f"disbursement-maker-{suffix}", email=f"disbursement-maker-{suffix}@example.test",
            password="test-password", is_staff=True,
        )
        self.checker = get_user_model().objects.create_user(
            username=f"disbursement-checker-{suffix}", email=f"disbursement-checker-{suffix}@example.test",
            password="test-password", is_staff=True,
        )
        self.snapshot = {
            "reference": "payroll-line:1234", "amount": Decimal("75000.00"), "currency": "UGX",
            "provider": "mtn_momo", "recipient_reference": "opaque-recipient",
            "recipient_masked": "+256 7** *** 5678", "recipient_verified_at": timezone.now(),
        }

    @patch("group_finance.disbursements._source_snapshot")
    def test_prepare_snapshots_source_without_provider_submission(self, source_snapshot):
        source_snapshot.return_value = self.snapshot
        instruction = prepare_disbursement_instruction(source_kind=DisbursementInstruction.SourceKind.PAYROLL_LINE, source_id=1234, actor=self.maker, idempotency_key="test-idempotency-1234")
        self.assertEqual(instruction.status, DisbursementInstruction.Status.AWAITING_APPROVAL)
        self.assertEqual(instruction.amount, Decimal("75000.00"))
        self.assertFalse(instruction.submitted_at)
        self.assertEqual(instruction.events.count(), 1)

    @patch("group_finance.disbursements._source_snapshot")
    def test_independent_checker_can_approve_instruction(self, source_snapshot):
        source_snapshot.return_value = self.snapshot
        instruction = prepare_disbursement_instruction(source_kind=DisbursementInstruction.SourceKind.PAYROLL_LINE, source_id=1235, actor=self.maker)
        approved = approve_disbursement_instruction(instruction_id=instruction.pk, actor=self.checker)
        self.assertEqual(approved.status, DisbursementInstruction.Status.APPROVED)
        self.assertEqual(approved.approved_by_id, self.checker.pk)
        self.assertFalse(approved.submitted_at)

    @patch("group_finance.disbursements._source_snapshot")
    def test_creator_cannot_approve_instruction(self, source_snapshot):
        source_snapshot.return_value = self.snapshot
        instruction = prepare_disbursement_instruction(source_kind=DisbursementInstruction.SourceKind.PAYROLL_LINE, source_id=1236, actor=self.maker)
        with self.assertRaises(ValidationError):
            approve_disbursement_instruction(instruction_id=instruction.pk, actor=self.maker)

    @patch("group_finance.disbursements._source_snapshot")
    def test_changed_recipient_snapshot_blocks_approval(self, source_snapshot):
        source_snapshot.return_value = self.snapshot
        instruction = prepare_disbursement_instruction(source_kind=DisbursementInstruction.SourceKind.PAYROLL_LINE, source_id=1237, actor=self.maker)
        changed = dict(self.snapshot)
        changed["recipient_reference"] = "different-recipient"
        source_snapshot.return_value = changed
        with self.assertRaises(ValidationError):
            approve_disbursement_instruction(instruction_id=instruction.pk, actor=self.checker)
