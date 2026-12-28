from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import DisbursementAttempt, DisbursementEvent, DisbursementInstruction


class DisbursementEngineModelTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_user(
            username="finance-maker", password="test-password", is_staff=True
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
