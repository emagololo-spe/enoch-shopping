"""Seller-owned private evidence upload into ETG's scan-gated media quarantine."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from integrations.general_media_storage import (
    GeneralMediaStorageError, _build_s3_client, store_quarantined_general_media_upload,
)
from integrations.models import GeneralMediaAsset

from .models import SellerAppeal, SellerCaseEvidence, SellerCaseEvidenceEvent


def store_seller_case_evidence(
    uploaded_file, *, seller, appeal, actor, evidence_type, description="", client=None,
):
    if not actor or not getattr(actor, "is_authenticated", False) or not actor.is_active:
        raise PermissionDenied("An active authenticated seller account is required.")
    if seller.user_id != actor.pk:
        raise PermissionDenied("Only the seller can upload evidence for this account.")
    if appeal.seller_id != seller.pk or appeal.status not in {
        SellerAppeal.Status.SUBMITTED, SellerAppeal.Status.IN_REVIEW,
    }:
        raise ValidationError("Evidence can only be attached to your own open appeal.")
    valid_types = {choice[0] for choice in SellerCaseEvidence.EvidenceType.choices}
    if evidence_type not in valid_types:
        raise ValidationError("Choose a valid evidence category.")
    description = (description or "").strip()
    if len(description) > 500:
        raise ValidationError("Evidence description cannot exceed 500 characters.")
    if uploaded_file is None:
        raise ValidationError("Choose a PDF, JPEG, PNG or WebP evidence file.")

    client = client or _build_s3_client()
    asset = None
    try:
        with transaction.atomic():
            asset = store_quarantined_general_media_upload(
                uploaded_file,
                asset_type=GeneralMediaAsset.AssetType.SELLER_EVIDENCE,
                owner=seller.user,
                created_by=actor,
                parent_type="seller_appeal",
                parent_id=appeal.pk,
                client=client,
            )
            evidence = SellerCaseEvidence.objects.create(
                seller=seller,
                appeal=appeal,
                asset=asset,
                evidence_type=evidence_type,
                description=description,
                uploaded_by=actor,
            )
            SellerCaseEvidenceEvent.objects.create(
                evidence=evidence, actor=actor,
                note="Evidence uploaded to private malware-scan quarantine.",
            )
            from notifications.services import create_notification
            recipients = set(
                get_user.pk for get_user in
                __import__("django.contrib.auth", fromlist=["get_user_model"]).get_user_model().objects.filter(
                    is_active=True, is_superuser=True
                )
            )
            review = getattr(seller, "case_review", None)
            if review and review.reviewer_id:
                recipients.add(review.reviewer_id)
            User = __import__("django.contrib.auth", fromlist=["get_user_model"]).get_user_model()
            for recipient in User.objects.filter(pk__in=recipients):
                create_notification(
                    recipient,
                    "Seller appeal evidence uploaded",
                    f"New private supporting evidence was uploaded for seller case #{seller.pk}. It remains unavailable until malware scanning completes.",
                    notification_type="account",
                    related_id=seller.pk,
                    related_type="seller_case_evidence",
                )
    except Exception:
        # The object is private and remains unavailable if the database operation fails.
        if asset is not None:
            try:
                client.delete_object(
                    Bucket=__import__("django.conf", fromlist=["settings"]).settings.ETG_MEDIA_STORAGE_BUCKET,
                    Key=asset.private_object_key,
                )
            except Exception:
                pass
        raise
    return evidence
