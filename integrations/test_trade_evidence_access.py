from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from integrations.models import (
    TradeComplianceReview, TradeEvidenceAccessEvent, TradeEvidenceRecord,
    TradeOpportunity,
)


class FakeStreamingBody:
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = False

    def iter_chunks(self, chunk_size):
        yield from self.chunks

    def close(self):
        self.closed = True


@override_settings(
    ETG_TRADE_STORAGE_ENABLED=True,
    ETG_TRADE_STORAGE_BUCKET="etg-private-test",
)
class StaffTradeEvidenceRetrievalTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="retrieve-staff", email="retrieve-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        trade_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:global-trade:supervisor",
        )
        self.staff.groups.add(trade_group)
        self.customer = User.objects.create_user(
            username="retrieve-customer", email="retrieve-customer@example.test",
            password="Strong-test-password-123",
        )
        opportunity = TradeOpportunity.objects.create(
            title="Retrieval test export", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Retrieval test",
            description="Retrieval test opportunity",
        )
        review = TradeComplianceReview.objects.create(opportunity=opportunity)
        self.checksum = "c" * 64
        self.record = TradeEvidenceRecord.objects.create(
            compliance_review=review,
            document_type=TradeEvidenceRecord.DocumentType.CONTRACT,
            title="Approved test contract",
            storage_backend="s3-approved",
            private_object_key="approved/test-object",
            sha256_checksum=self.checksum,
            content_type="application/pdf",
            file_size_bytes=11,
            scan_status=TradeEvidenceRecord.ScanStatus.CLEAN,
            review_status=TradeEvidenceRecord.ReviewStatus.ACCEPTED,
        )
        self.url = reverse(
            "integrations:retrieve_trade_evidence",
            kwargs={"evidence_id": self.record.pk},
        )

    @patch("integrations.views.verify_private_trade_storage")
    @patch("integrations.views._build_s3_client")
    def test_staff_receives_attachment_and_access_is_audited(self, build_client, verify):
        body = FakeStreamingBody([b"%PDF-", b"sample"])
        client = Mock()
        client.head_object.return_value = {
            "ContentLength": 11,
            "ETag": "\"test-etag\"",
            "Metadata": {"sha256": self.checksum},
        }
        client.get_object.return_value = {"Body": body}
        build_client.return_value = client
        verify.return_value = {"ready": True}
        self.client.force_login(self.staff)

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "private, no-store, max-age=0")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(b"".join(response.streaming_content), b"%PDF-sample")
        self.assertTrue(body.closed)
        event = TradeEvidenceAccessEvent.objects.get()
        self.assertEqual(event.evidence, self.record)
        self.assertEqual(event.accessed_by, self.staff)
        self.assertEqual(event.storage_key, "approved/test-object")
        client.get_object.assert_called_once_with(
            Bucket="etg-private-test", Key="approved/test-object", IfMatch="\"test-etag\""
        )

    @patch("integrations.views._build_s3_client")
    def test_customer_cannot_retrieve_internal_evidence(self, build_client):
        self.client.force_login(self.customer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TradeEvidenceAccessEvent.objects.count(), 0)
        build_client.assert_not_called()

    @patch("integrations.views._build_s3_client")
    def test_quarantine_or_pending_evidence_is_not_retrievable(self, build_client):
        self.record.storage_backend = "s3-quarantine"
        self.record.private_object_key = "quarantine/object"
        self.record.save(update_fields=("storage_backend", "private_object_key"))
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(TradeEvidenceAccessEvent.objects.count(), 0)
        build_client.assert_not_called()

    @patch("integrations.views.verify_private_trade_storage")
    @patch("integrations.views._build_s3_client")
    def test_object_checksum_mismatch_blocks_retrieval(self, build_client, verify):
        client = Mock()
        client.head_object.return_value = {
            "ContentLength": 11,
            "ETag": "\"test-etag\"",
            "Metadata": {"sha256": "d" * 64},
        }
        build_client.return_value = client
        verify.return_value = {"ready": True}
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(TradeEvidenceAccessEvent.objects.count(), 0)
        client.get_object.assert_not_called()

    def test_access_events_cannot_be_edited_or_deleted(self):
        event = TradeEvidenceAccessEvent.objects.create(
            evidence=self.record, accessed_by=self.staff,
            storage_key="approved/test-object",
        )
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    @patch("integrations.views._build_s3_client")
    def test_deleted_evidence_cannot_be_retrieved(self, build_client):
        self.record.storage_deletion_status = "deleted"
        self.record.storage_deleted_at = timezone.now()
        self.record.save(update_fields=("storage_deletion_status", "storage_deleted_at", "updated_at"))
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(TradeEvidenceAccessEvent.objects.count(), 0)
        build_client.assert_not_called()
