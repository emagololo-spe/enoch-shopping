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
