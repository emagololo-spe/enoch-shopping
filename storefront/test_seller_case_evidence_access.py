from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from integrations.models import GeneralMediaAsset
from sellers.models import SellerAppeal, SellerCaseEvidence, SellerProfile


User = get_user_model()


class SellerCaseEvidenceDownloadViewTests(TestCase):
    def setUp(self):
        self.seller_user = User.objects.create_user(
            username="evidence-download-seller", email="evidence-download@example.test",
            password="StrongPass!234",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Download Evidence Store",
            store_slug="download-evidence-store", status=SellerProfile.Status.SUSPENDED,
        )
        self.appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Please review the seller account decision.",
        )
        self.asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/view-test",
            sha256_checksum="1" * 64,
            content_type="application/pdf",
            file_size_bytes=64,
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
        )
        self.evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=self.asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        self.url = reverse(
            "storefront:seller_case_evidence_download", args=[self.evidence.pk]
        )

    def test_download_requires_login(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_download_stream_is_attachment_with_private_headers(self):
        self.client.force_login(self.seller_user)
        with patch(
            "sellers.evidence.open_seller_case_evidence",
            return_value=(self.evidence, BytesIO(b"private evidence")),
        ):
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertIn("attachment", response["Content-Disposition"])
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
            self.assertEqual(b"".join(response.streaming_content), b"private evidence")

    def test_download_endpoint_rejects_post(self):
        self.client.force_login(self.seller_user)
        self.assertEqual(self.client.post(self.url).status_code, 405)
