from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from integrations.models import TradeComplianceReview, TradeEvidenceRecord, TradeOpportunity
from integrations.trade_promotion import (
    TradeEvidencePromotionError,
    promote_clean_trade_evidence,
)


@override_settings(
    ETG_TRADE_STORAGE_ENABLED=True,
    ETG_TRADE_STORAGE_BUCKET="etg-private-test",
)
class TradeEvidencePromotionTests(TestCase):
    def setUp(self):
        opportunity = TradeOpportunity.objects.create(
            title="Uganda coffee export",
            kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee",
            origin_country="Uganda",
            destination_country="Kenya",
            summary="Coffee export opportunity",
            description="Internal test opportunity",
        )
        review = TradeComplianceReview.objects.create(opportunity=opportunity)
        self.checksum = "a" * 64
        self.record = TradeEvidenceRecord.objects.create(
            compliance_review=review,
            document_type=TradeEvidenceRecord.DocumentType.CONTRACT,
            title="Signed contract",
            storage_backend="s3-quarantine",
            private_object_key="quarantine/test-object",
            sha256_checksum=self.checksum,
            content_type="application/pdf",
            file_size_bytes=12,
            scan_status=TradeEvidenceRecord.ScanStatus.CLEAN,
            review_status=TradeEvidenceRecord.ReviewStatus.ACCEPTED,
        )
        self.client = Mock()
        self.client.head_object.side_effect = [
            {"ContentLength": 12, "Metadata": {"sha256": self.checksum}},
            {"ContentLength": 12, "Metadata": {"sha256": self.checksum}},
        ]

    @patch("integrations.trade_promotion.verify_private_trade_storage")
    def test_clean_accepted_evidence_is_copied_and_pointer_switched(self, verify):
        verify.return_value = {"ready": True}
        with self.captureOnCommitCallbacks(execute=True):
            promoted = promote_clean_trade_evidence(self.record.pk, client=self.client)
        self.record.refresh_from_db()
        self.assertEqual(promoted.storage_backend, "s3-approved")
        self.assertTrue(promoted.private_object_key.startswith("approved/"))
        self.assertEqual(self.record.private_object_key, promoted.private_object_key)
        self.client.copy_object.assert_called_once()
        self.client.delete_object.assert_called_once_with(
            Bucket="etg-private-test", Key="quarantine/test-object"
        )

    @patch("integrations.trade_promotion.verify_private_trade_storage")
    def test_pending_review_cannot_be_promoted(self, verify):
        verify.return_value = {"ready": True}
        self.record.review_status = TradeEvidenceRecord.ReviewStatus.PENDING
        self.record.save(update_fields=("review_status",))
        with self.assertRaises(TradeEvidencePromotionError):
            promote_clean_trade_evidence(self.record.pk, client=self.client)
        self.client.copy_object.assert_not_called()

    @patch("integrations.trade_promotion.verify_private_trade_storage")
    def test_non_clean_evidence_cannot_be_promoted(self, verify):
        verify.return_value = {"ready": True}
        self.record.scan_status = TradeEvidenceRecord.ScanStatus.ERROR
        self.record.review_status = TradeEvidenceRecord.ReviewStatus.PENDING
        self.record.save(update_fields=("scan_status", "review_status"))
        with self.assertRaises(TradeEvidencePromotionError):
            promote_clean_trade_evidence(self.record.pk, client=self.client)
        self.client.copy_object.assert_not_called()

    @patch("integrations.trade_promotion.verify_private_trade_storage")
    def test_copy_integrity_failure_keeps_quarantine_pointer(self, verify):
        verify.return_value = {"ready": True}
        self.client.head_object.side_effect = [
            {"ContentLength": 12, "Metadata": {"sha256": self.checksum}},
            {"ContentLength": 11, "Metadata": {"sha256": self.checksum}},
        ]
        with self.assertRaises(TradeEvidencePromotionError):
            promote_clean_trade_evidence(self.record.pk, client=self.client)
        self.record.refresh_from_db()
        self.assertEqual(self.record.storage_backend, "s3-quarantine")
        self.assertEqual(self.record.private_object_key, "quarantine/test-object")
        self.client.delete_object.assert_called_once()
