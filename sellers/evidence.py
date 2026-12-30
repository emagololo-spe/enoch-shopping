"""Private, scan-gated seller case evidence retrieval."""
from django.conf import settings
from django.core.exceptions import PermissionDenied

from integrations.general_media_storage import (
    GeneralMediaStorageError, _build_s3_client, verify_general_media_storage,
)
from integrations.models import GeneralMediaAsset

from .case_reviews import has_explicit_shopping_supervisor_scope
from .models import SellerCaseEvidence, SellerCaseEvidenceAccessEvent, SellerCaseReview


class SellerCaseEvidenceError(Exception):
    """Seller evidence could not be retrieved safely."""


def open_seller_case_evidence(evidence_id, *, actor, client=None):
    """Open only clean-scanned evidence for its seller, assigned investigator or owner."""
    if not actor or not getattr(actor, "is_authenticated", False) or not actor.is_active:
        raise PermissionDenied("An active authenticated account is required.")

    evidence = SellerCaseEvidence.objects.select_related(
        "seller", "seller__user", "appeal", "asset"
    ).filter(pk=evidence_id).first()
    if evidence is None:
        raise SellerCaseEvidenceError("Seller evidence was not found.")

    is_seller = evidence.seller.user_id == actor.pk
    is_owner = bool(actor.is_staff and actor.is_superuser)
    review = SellerCaseReview.objects.filter(seller_id=evidence.seller_id).only("reviewer_id").first()
    is_assigned_reviewer = bool(
        actor.is_staff
        and review
        and review.reviewer_id == actor.pk
        and not actor.is_superuser
        and has_explicit_shopping_supervisor_scope(actor)
        and evidence.appeal.status in {
            "submitted", "in_review",
        }
    )
    if not (is_seller or is_owner or is_assigned_reviewer):
        raise PermissionDenied("You are not authorised to access this seller evidence.")

    asset = evidence.asset
    if (
        asset.asset_type != GeneralMediaAsset.AssetType.SELLER_EVIDENCE
        or asset.processing_status != GeneralMediaAsset.ProcessingStatus.CLEAN
        or not asset.scanned_at
        or asset.owner_id != evidence.seller.user_id
        or asset.storage_backend != "s3-media-quarantine"
        or not asset.private_object_key.startswith("media-quarantine/")
        or asset.private_object_key.startswith("/")
        or any(part in {"", ".", ".."} for part in asset.private_object_key.split("/"))
    ):
        raise PermissionDenied("Evidence is unavailable until private storage and malware scanning have passed.")

    try:
        client = client or _build_s3_client()
        if not verify_general_media_storage(client=client).get("ready"):
            raise SellerCaseEvidenceError("Private evidence storage did not pass its security checks.")
        bucket = settings.ETG_MEDIA_STORAGE_BUCKET
        head = client.head_object(Bucket=bucket, Key=asset.private_object_key)
        metadata = head.get("Metadata") or {}
        if (
            head.get("ContentLength") != asset.file_size_bytes
            or metadata.get("sha256", "").lower() != asset.sha256_checksum.lower()
            or metadata.get("detected-content-type") != asset.content_type
        ):
            raise SellerCaseEvidenceError("Private evidence integrity verification failed.")
        result = client.get_object(
            Bucket=bucket, Key=asset.private_object_key, IfMatch=head.get("ETag")
        )
        body = result.get("Body")
        if body is None:
            raise SellerCaseEvidenceError("Private evidence stream was unavailable.")
        SellerCaseEvidenceAccessEvent.objects.create(
            evidence=evidence, actor=actor,
        )
        return evidence, body
    except (PermissionDenied, SellerCaseEvidenceError):
        raise
    except Exception as exc:
        raise SellerCaseEvidenceError("Secure seller evidence retrieval failed.") from exc
