from datetime import timedelta
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from integrations.models import (
    TradeComplianceReview, TradeEvidenceDeletionApproval, TradeEvidenceDeletionEvent, TradeEvidenceRecord,
    TradeOpportunity,
)


@override_settings(
    ETG_TRADE_STORAGE_ENABLED=True,
    ETG_TRADE_STORAGE_BUCKET="etg-private-test",
    ETG_TRADE_EVIDENCE_RETENTION_DAYS=3650,
)
class TradeEvidenceRetentionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_superuser(
            username="retention-owner", email="retention-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="retention-staff", email="retention-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        opportunity = TradeOpportunity.objects.create(
            title="Retention test export", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Retention test",
            description="Retention test opportunity",
        )
        review = TradeComplianceReview.objects.create(opportunity=opportunity)
        self.record = TradeEvidenceRecord.objects.create(
            compliance_review=review,
            document_type=TradeEvidenceRecord.DocumentType.CONTRACT,
            title="Retention test contract",
            storage_backend="s3-approved",
            private_object_key="approved/retention-test",
            sha256_checksum="a" * 64,
            file_size_bytes=10,
            scan_status=TradeEvidenceRecord.ScanStatus.CLEAN,
            review_status=TradeEvidenceRecord.ReviewStatus.ACCEPTED,
        )
        self.default_retention_until = self.record.retention_until
        self.record.retention_until = timezone.localdate() - timedelta(days=1)
        self.record.save(update_fields=("retention_until", "updated_at"))

    def test_new_evidence_receives_configured_retention_date(self):
        self.assertEqual(
            self.default_retention_until,
            timezone.localdate() + timedelta(days=3650),
        )

    def test_legal_hold_requires_reason_actor_and_timestamp(self):
        self.record.legal_hold = True
        with self.assertRaises(ValidationError):
            self.record.save()
        self.record.legal_hold_reason = "Preserve for an active dispute"
        self.record.legal_hold_set_by = self.owner
        self.record.legal_hold_set_at = timezone.now()
        self.record.save()
        self.record.refresh_from_db()
        self.assertTrue(self.record.legal_hold)

    def test_held_evidence_is_never_listed_for_deletion(self):
        self.record.legal_hold = True
        self.record.legal_hold_reason = "Active dispute"
        self.record.legal_hold_set_by = self.owner
        self.record.legal_hold_set_at = timezone.now()
        self.record.save()
        with patch("integrations.management.commands.delete_expired_trade_evidence._build_s3_client") as build:
            with patch("integrations.management.commands.delete_expired_trade_evidence.verify_private_trade_storage") as verify:
                call_command("delete_expired_trade_evidence", stdout=Mock())
        build.assert_not_called()
        verify.assert_not_called()

    def test_dry_run_never_deletes_objects(self):
        client = Mock()
        with patch("integrations.management.commands.delete_expired_trade_evidence._build_s3_client", return_value=client) as build:
            call_command("delete_expired_trade_evidence", stdout=Mock())
        build.assert_not_called()
        client.delete_object.assert_not_called()

    @patch("integrations.management.commands.delete_expired_trade_evidence.verify_private_trade_storage")
    @patch("integrations.management.commands.delete_expired_trade_evidence._build_s3_client")
    def test_explicit_superuser_deletion_keeps_metadata_and_audit(self, build, verify):
        client = Mock()
        client.delete_object.return_value = {"ResponseMetadata": {"HTTPStatusCode": 204}}
        build.return_value = client
        verify.return_value = {"ready": True}
        approval = TradeEvidenceDeletionApproval.objects.create(
            evidence=self.record, approved_by=self.owner,
            reason="Approved retention expiry after records review",
        )
        call_command(
            "delete_expired_trade_evidence", "--delete",
            "--approval-id", str(approval.pk), stdout=Mock(),
        )
        self.record.refresh_from_db()
        self.assertEqual(self.record.storage_deletion_status, "deleted")
        self.assertIsNotNone(self.record.storage_deleted_at)
        self.assertEqual(self.record.private_object_key, "approved/retention-test")
        self.assertEqual(
            list(self.record.deletion_events.values_list("action", flat=True)).count("requested"), 1
        )
        self.assertEqual(
            list(self.record.deletion_events.values_list("action", flat=True)).count("deleted"), 1
        )
        client.delete_object.assert_called_once_with(
            Bucket="etg-private-test", Key="approved/retention-test"
        )

    def test_non_superuser_cannot_authorise_deletion(self):
        with self.assertRaises(ValidationError):
            TradeEvidenceDeletionApproval.objects.create(
                evidence=self.record, approved_by=self.staff, reason="Attempt",
            )

    def test_deletion_event_is_append_only(self):
        event = TradeEvidenceDeletionEvent.objects.create(
            evidence=self.record,
            action=TradeEvidenceDeletionEvent.Action.REQUESTED,
            object_key=self.record.private_object_key,
            sha256_checksum=self.record.sha256_checksum,
            approved_by=self.owner,
            reason="Retention expiry",
        )
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_expired_pending_or_unscanned_evidence_is_not_eligible(self):
        self.record.review_status = TradeEvidenceRecord.ReviewStatus.PENDING
        self.record.scan_status = TradeEvidenceRecord.ScanStatus.ERROR
        self.record.save(update_fields=("review_status", "scan_status", "updated_at"))
        with patch("integrations.management.commands.delete_expired_trade_evidence._build_s3_client") as build:
            call_command("delete_expired_trade_evidence", stdout=Mock())
        build.assert_not_called()

    @patch("integrations.management.commands.delete_expired_trade_evidence.verify_private_trade_storage")
    @patch("integrations.management.commands.delete_expired_trade_evidence._build_s3_client")
    def test_storage_failure_is_audited_and_record_remains_retryable(self, build, verify):
        client = Mock()
        client.delete_object.side_effect = RuntimeError("provider unavailable")
        build.return_value = client
        verify.return_value = {"ready": True}
        approval = TradeEvidenceDeletionApproval.objects.create(
            evidence=self.record, approved_by=self.owner,
            reason="Approved expiry; provider failure test",
        )
        call_command(
            "delete_expired_trade_evidence", "--delete",
            "--approval-id", str(approval.pk), stdout=Mock(), stderr=Mock(),
        )
        self.record.refresh_from_db()
        self.assertEqual(self.record.storage_deletion_status, "failed")
        self.assertIsNone(self.record.storage_deleted_at)
        self.assertTrue(self.record.deletion_events.filter(action="failed").exists())
