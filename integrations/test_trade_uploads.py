from unittest.mock import Mock

from django.test import SimpleTestCase, override_settings

from integrations.private_storage import verify_private_trade_storage
from integrations.trade_uploads import TradeUploadError, store_quarantined_trade_upload


class UploadedBytes:
    def __init__(self, data):
        self.data = data
        self.size = len(data)

    def chunks(self):
        yield self.data[:7]
        yield self.data[7:]


@override_settings(ETG_TRADE_STORAGE_REGION="us-east-1", ETG_TRADE_STORAGE_ENDPOINT_URL="")
class TradeQuarantineUploadTests(SimpleTestCase):
    def private_client(self):
        client = Mock()
        client.head_bucket.return_value = {}
        client.get_public_access_block.return_value = {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True, "IgnorePublicAcls": True,
                "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
            }
        }
        client.get_bucket_ownership_controls.return_value = {
            "OwnershipControls": {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}
        }
        client.get_bucket_encryption.return_value = {
            "ServerSideEncryptionConfiguration": {
                "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
            }
        }
        return client

    @override_settings(ETG_TRADE_UPLOAD_ENABLED=False)
    def test_uploads_are_disabled_by_default(self):
        with self.assertRaisesMessage(TradeUploadError, "uploads are disabled"):
            store_quarantined_trade_upload(UploadedBytes(b"%PDF-test"))

    @override_settings(
        ETG_TRADE_UPLOAD_ENABLED=True, ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_SCAN_ENABLED=False,
    )
    def test_upload_requires_malware_scanning_switch(self):
        with self.assertRaisesMessage(TradeUploadError, "Malware scanning"):
            store_quarantined_trade_upload(UploadedBytes(b"%PDF-test"))

    @override_settings(
        ETG_TRADE_UPLOAD_ENABLED=True, ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_SCAN_ENABLED=True, ETG_TRADE_UPLOAD_MAX_BYTES=100,
        ETG_TRADE_STORAGE_BUCKET="etg-private-test",
    )
    def test_rejects_unknown_file_signature(self):
        with self.assertRaisesMessage(TradeUploadError, "Only valid PDF"):
            store_quarantined_trade_upload(UploadedBytes(b"not-a-real-document"))

    @override_settings(
        ETG_TRADE_UPLOAD_ENABLED=True, ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_SCAN_ENABLED=True, ETG_TRADE_UPLOAD_MAX_BYTES=5,
    )
    def test_rejects_oversized_file_before_storage(self):
        client = self.private_client()
        with self.assertRaisesMessage(TradeUploadError, "size limit"):
            store_quarantined_trade_upload(UploadedBytes(b"%PDF-document"), client=client)
        client.put_object.assert_not_called()

    @override_settings(
        ETG_TRADE_UPLOAD_ENABLED=True, ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_SCAN_ENABLED=True, ETG_TRADE_UPLOAD_MAX_BYTES=100,
        ETG_TRADE_STORAGE_BUCKET="etg-private-test",
        ETG_TRADE_STORAGE_KMS_KEY_ID="",
    )
    def test_valid_pdf_is_streamed_to_generated_quarantine_key(self):
        client = self.private_client()
        result = store_quarantined_trade_upload(UploadedBytes(b"%PDF-1.7 sample"), client=client)
        self.assertEqual(result["storage_backend"], "s3-quarantine")
        self.assertTrue(result["private_object_key"].startswith("quarantine/"))
        self.assertEqual(result["content_type"], "application/pdf")
        self.assertEqual(result["file_size_bytes"], len(b"%PDF-1.7 sample"))
        args = client.put_object.call_args.kwargs
        self.assertEqual(args["ContentType"], "application/octet-stream")
        self.assertEqual(args["ContentDisposition"], "attachment")
        self.assertNotIn("ACL", args)
        self.assertEqual(args["Metadata"]["sha256"], result["sha256_checksum"])

    @override_settings(
        ETG_TRADE_UPLOAD_ENABLED=True, ETG_TRADE_STORAGE_ENABLED=True,
        ETG_TRADE_SCAN_ENABLED=True, ETG_TRADE_UPLOAD_MAX_BYTES=100,
        ETG_TRADE_STORAGE_BUCKET="etg-private-test",
    )
    def test_storage_verification_failure_prevents_put(self):
        client = self.private_client()
        client.get_public_access_block.return_value = {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": False, "IgnorePublicAcls": True,
                "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
            }
        }
        with self.assertRaisesMessage(TradeUploadError, "security verification"):
            store_quarantined_trade_upload(UploadedBytes(b"%PDF-sample"), client=client)
        client.put_object.assert_not_called()


from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from unittest.mock import patch

from integrations.models import TradeComplianceReview, TradeEvidenceRecord, TradeOpportunity


class StaffTradeEvidenceUploadViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="upload-staff", email="upload-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        from django.contrib.auth.models import Group
        trade_group, _ = Group.objects.get_or_create(
            name="ETG:DIVISION:global-trade:supervisor",
        )
        self.staff.groups.add(trade_group)
        self.customer = User.objects.create_user(
            username="upload-customer", email="upload-customer@example.test",
            password="Strong-test-password-123",
        )
        opportunity = TradeOpportunity.objects.create(
            title="Upload test export", kind=TradeOpportunity.Kind.EXPORT,
            product_or_sector="Coffee", origin_country="Uganda",
            destination_country="Kenya", summary="Upload test",
            description="Upload test opportunity",
        )
        self.review = TradeComplianceReview.objects.create(opportunity=opportunity)
        self.url = reverse("integrations:upload_trade_evidence")

    @override_settings(ETG_TRADE_UPLOAD_ENABLED=False)
    def test_upload_route_fails_closed_when_feature_is_disabled(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {"compliance_review": self.review.pk})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TradeEvidenceRecord.objects.count(), 0)

    @override_settings(ETG_TRADE_UPLOAD_ENABLED=True)
    def test_customer_cannot_upload_evidence(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.url, {"compliance_review": self.review.pk})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TradeEvidenceRecord.objects.count(), 0)

    @override_settings(ETG_TRADE_UPLOAD_ENABLED=True)
    @patch("integrations.views.store_quarantined_trade_upload")
    def test_staff_upload_creates_queued_pending_evidence(self, store):
        store.return_value = {
            "storage_backend": "s3-quarantine",
            "private_object_key": "quarantine/generated-random-key",
            "sha256_checksum": "b" * 64,
            "content_type": "application/pdf",
            "file_size_bytes": 12,
        }
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {
            "compliance_review": self.review.pk,
            "document_type": TradeEvidenceRecord.DocumentType.CONTRACT,
            "title": "Signed contract copy",
            "issuing_country": "Uganda",
            "reference_number": "CON-2026-01",
            "evidence_file": SimpleUploadedFile("contract.pdf", b"%PDF-sample", content_type="application/pdf"),
        })
        self.assertEqual(response.status_code, 302)
        record = TradeEvidenceRecord.objects.get()
        self.assertEqual(record.recorded_by, self.staff)
        self.assertEqual(record.scan_status, TradeEvidenceRecord.ScanStatus.QUEUED)
        self.assertEqual(record.review_status, TradeEvidenceRecord.ReviewStatus.PENDING)
        self.assertEqual(record.private_object_key, "quarantine/generated-random-key")
        store.assert_called_once()

    @override_settings(ETG_TRADE_UPLOAD_ENABLED=True)
    @patch("integrations.views.store_quarantined_trade_upload")
    @patch("integrations.views._build_s3_client")
    def test_database_validation_failure_attempts_quarantine_cleanup(self, storage_client, store):
        store.return_value = {
            "storage_backend": "s3-quarantine",
            "private_object_key": "quarantine/orphan-candidate",
            "sha256_checksum": "invalid",
            "content_type": "application/pdf",
            "file_size_bytes": 12,
        }
        self.client.force_login(self.staff)
        response = self.client.post(self.url, {
            "compliance_review": self.review.pk,
            "document_type": TradeEvidenceRecord.DocumentType.CONTRACT,
            "title": "Bad metadata contract",
            "evidence_file": SimpleUploadedFile("contract.pdf", b"%PDF-sample"),
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TradeEvidenceRecord.objects.count(), 0)
        storage_client.return_value.delete_object.assert_called_once_with(
            Bucket=settings.ETG_TRADE_STORAGE_BUCKET,
            Key="quarantine/orphan-candidate",
        )
