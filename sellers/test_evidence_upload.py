from io import BytesIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from integrations.general_media_storage import GeneralMediaStorageError
from integrations.models import GeneralMediaAsset
from notifications.models import Notification
from sellers.evidence import open_seller_case_evidence
from sellers.evidence_upload import store_seller_case_evidence
from users.access_control import division_group_name
from sellers.models import (
    SellerAppeal, SellerCaseEvidence, SellerCaseEvidenceAccessEvent, SellerCaseReview, SellerProfile,
)


User = get_user_model()


class SellerCaseEvidenceTests(TestCase):
    def setUp(self):
        self.seller_user = User.objects.create_user(
            username="evidence-seller", email="evidence-seller@example.test",
            password="StrongPass!234",
        )
        self.owner = User.objects.create_superuser(
            username="evidence-owner", email="evidence-owner@example.test",
            password="StrongPass!234",
        )
        self.other_user = User.objects.create_user(
            username="evidence-other", email="evidence-other@example.test",
            password="StrongPass!234",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Evidence Store",
            store_slug="evidence-store", status=SellerProfile.Status.SUSPENDED,
        )
        self.appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Please reconsider my seller suspension.",
        )
        self.client_s3 = Mock()
        self.client_s3.put_object.return_value = {}
        self.client_s3.delete_object.return_value = {}
        self.pdf = b"%PDF-1.7\nprivate seller supporting document"

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
        ETG_SELLER_EVIDENCE_MAX_BYTES=1024 * 1024,
    )
    @patch("integrations.general_media_storage.verify_general_media_storage", return_value={"ready": True})
    def test_seller_uploads_pdf_to_private_quarantine(self, verify):
        upload = SimpleUploadedFile("proof.pdf", self.pdf, content_type="application/pdf")
        evidence = store_seller_case_evidence(
            upload, seller=self.seller, appeal=self.appeal,
            actor=self.seller_user, evidence_type="business",
            description="Business supporting document", client=self.client_s3,
        )
        self.assertEqual(evidence.asset.asset_type, GeneralMediaAsset.AssetType.SELLER_EVIDENCE)
        self.assertEqual(evidence.asset.processing_status, GeneralMediaAsset.ProcessingStatus.QUEUED)
        self.assertTrue(evidence.asset.private_object_key.startswith("media-quarantine/"))
        self.assertEqual(evidence.asset.content_type, "application/pdf")
        self.client_s3.put_object.assert_called_once()
        self.assertEqual(evidence.events.count(), 1)
        self.assertTrue(Notification.objects.filter(
            user=self.owner, title="Seller appeal evidence uploaded"
        ).exists())

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
        ETG_SELLER_EVIDENCE_MAX_BYTES=8,
    )
    @patch("integrations.general_media_storage.verify_general_media_storage", return_value={"ready": True})
    def test_oversized_evidence_is_rejected(self, verify):
        upload = SimpleUploadedFile("proof.pdf", self.pdf, content_type="application/pdf")
        with self.assertRaises(GeneralMediaStorageError):
            store_seller_case_evidence(
                upload, seller=self.seller, appeal=self.appeal,
                actor=self.seller_user, evidence_type="business", client=self.client_s3,
            )
        self.client_s3.put_object.assert_not_called()

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
        ETG_SELLER_EVIDENCE_MAX_BYTES=1024 * 1024,
    )
    @patch("integrations.general_media_storage.verify_general_media_storage", return_value={"ready": True})
    def test_seller_cannot_upload_evidence_for_another_seller(self, verify):
        upload = SimpleUploadedFile("proof.pdf", self.pdf, content_type="application/pdf")
        with self.assertRaises(PermissionDenied):
            store_seller_case_evidence(
                upload, seller=self.seller, appeal=self.appeal,
                actor=self.other_user, evidence_type="business", client=self.client_s3,
            )
        self.client_s3.put_object.assert_not_called()

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
        ETG_SELLER_EVIDENCE_MAX_BYTES=1024 * 1024,
    )
    @patch("integrations.general_media_storage.verify_general_media_storage", return_value={"ready": True})
    def test_invalid_signature_is_rejected(self, verify):
        upload = SimpleUploadedFile("fake.pdf", b"not a PDF", content_type="application/pdf")
        with self.assertRaises(Exception):
            store_seller_case_evidence(
                upload, seller=self.seller, appeal=self.appeal,
                actor=self.seller_user, evidence_type="business", client=self.client_s3,
            )
        self.client_s3.put_object.assert_not_called()

    @override_settings(
        ETG_MEDIA_STORAGE_ENABLED=True,
        ETG_MEDIA_STORAGE_BUCKET="etg-private-test",
    )
    @patch("sellers.evidence.verify_general_media_storage", return_value={"ready": True})
    def test_only_clean_scanned_evidence_can_be_downloaded_and_access_is_audited(self, verify):
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/test-evidence",
            sha256_checksum="a" * 64,
            content_type="application/pdf",
            file_size_bytes=len(self.pdf),
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
            scanned_at=timezone.now(),
        )
        evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        self.client_s3.head_object.return_value = {
            "ContentLength": len(self.pdf),
            "Metadata": {"sha256": "a" * 64, "detected-content-type": "application/pdf"},
            "ETag": '"private-object-etag"',
        }
        self.client_s3.get_object.return_value = {"Body": BytesIO(self.pdf)}
        with patch("sellers.evidence._build_s3_client", return_value=self.client_s3):
            returned_evidence, body = open_seller_case_evidence(
                evidence.pk, actor=self.seller_user
            )
        self.assertEqual(returned_evidence.pk, evidence.pk)
        self.assertEqual(body.read(), self.pdf)
        self.assertEqual(SellerCaseEvidenceAccessEvent.objects.count(), 1)

    def test_unauthorised_user_cannot_download_private_evidence(self):
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/private-test",
            sha256_checksum="b" * 64,
            content_type="application/pdf",
            file_size_bytes=100,
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
            scanned_at=timezone.now(),
        )
        evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        with self.assertRaises(PermissionDenied):
            open_seller_case_evidence(evidence.pk, actor=self.other_user)

    def test_currently_assigned_shopping_supervisor_can_download_clean_evidence(self):
        reviewer = User.objects.create_user(
            username="evidence-reviewer", email="evidence-reviewer@example.test",
            password="StrongPass!234", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        reviewer.groups.add(group)
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/assigned-reviewer",
            sha256_checksum="d" * 64,
            content_type="application/pdf",
            file_size_bytes=len(self.pdf),
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
            scanned_at=timezone.now(),
        )
        evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=reviewer, assigned_by=self.owner,
        )
        self.client_s3.head_object.return_value = {
            "ContentLength": len(self.pdf),
            "Metadata": {"sha256": "d" * 64, "detected-content-type": "application/pdf"},
            "ETag": '"reviewer-private-etag"',
        }
        self.client_s3.get_object.return_value = {"Body": BytesIO(self.pdf)}
        with patch("sellers.evidence._build_s3_client", return_value=self.client_s3), patch(
            "sellers.evidence.verify_general_media_storage", return_value={"ready": True}
        ):
            returned, body = open_seller_case_evidence(evidence.pk, actor=reviewer)
        self.assertEqual(returned.pk, evidence.pk)
        self.assertEqual(body.read(), self.pdf)

    def test_reviewer_loses_evidence_access_when_shopping_scope_is_revoked(self):
        reviewer = User.objects.create_user(
            username="revoked-evidence-reviewer", email="revoked-evidence@example.test",
            password="StrongPass!234", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        reviewer.groups.add(group)
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/revoked-reviewer",
            sha256_checksum="f" * 64,
            content_type="application/pdf",
            file_size_bytes=len(self.pdf),
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
            scanned_at=timezone.now(),
        )
        evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=reviewer, assigned_by=self.owner,
        )
        reviewer.groups.remove(group)
        with self.assertRaises(PermissionDenied):
            open_seller_case_evidence(evidence.pk, actor=reviewer)

    def test_assigned_reviewer_cannot_access_evidence_from_closed_appeal(self):
        reviewer = User.objects.create_user(
            username="closed-evidence-reviewer", email="closed-evidence@example.test",
            password="StrongPass!234", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "supervisor")
        )
        reviewer.groups.add(group)
        self.appeal.status = SellerAppeal.Status.CLOSED
        self.appeal.save(update_fields=["status"])
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/closed-appeal",
            sha256_checksum="e" * 64,
            content_type="application/pdf",
            file_size_bytes=len(self.pdf),
            processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
            scanned_at=timezone.now(),
        )
        evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=reviewer, assigned_by=self.owner,
        )
        with self.assertRaises(PermissionDenied):
            open_seller_case_evidence(evidence.pk, actor=reviewer)

    def test_pending_scan_evidence_is_never_downloadable(self):
        asset = GeneralMediaAsset.objects.create(
            asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
            storage_backend="s3-media-quarantine",
            private_object_key="media-quarantine/pending-test",
            sha256_checksum="c" * 64,
            content_type="application/pdf",
            file_size_bytes=100,
            processing_status=GeneralMediaAsset.ProcessingStatus.QUEUED,
            owner=self.seller_user,
            created_by=self.seller_user,
            parent_type="seller_appeal", parent_id=self.appeal.pk,
        )
        evidence = SellerCaseEvidence.objects.create(
            seller=self.seller, appeal=self.appeal, asset=asset,
            evidence_type="business", uploaded_by=self.seller_user,
        )
        with self.assertRaises(PermissionDenied):
            open_seller_case_evidence(evidence.pk, actor=self.seller_user)
