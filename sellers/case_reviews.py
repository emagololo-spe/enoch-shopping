"""Scoped seller case investigation assignment and submission services.

Investigators can recommend actions but cannot change SellerProfile.status.
Only the Group Owner's existing audited verification/appeal workflows make final decisions.
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from users.access_control import division_group_name
from .models import SellerCaseReview, SellerCaseReviewEvent, SellerProfile


def has_explicit_shopping_supervisor_scope(user):
    if not getattr(user, "is_authenticated", False) or not user.is_active or not user.is_staff:
        return False
    allowed = [
        division_group_name("shopping", "supervisor"),
        division_group_name("shopping", "owner"),
    ]
    return user.groups.filter(name__in=allowed).exists()


def _require_group_owner(actor):
    if not getattr(actor, "is_authenticated", False) or not actor.is_active or not actor.is_superuser:
        raise PermissionDenied("Only the Group Owner can assign or reassign seller investigations.")


def assign_seller_case_review(actor, seller_id, reviewer_id, note=""):
    """Assign or reassign a seller investigation to an active Shopping supervisor."""
    _require_group_owner(actor)
    note = (note or "").strip()
    if len(note) > 1000:
        raise ValidationError("Assignment note cannot exceed 1,000 characters.")

    with transaction.atomic():
        try:
            seller = SellerProfile.objects.select_for_update().select_related("user").get(pk=seller_id)
        except (SellerProfile.DoesNotExist, ValueError, TypeError):
            raise ValidationError("The seller case could not be found.")
        if seller.status not in {SellerProfile.Status.PENDING, SellerProfile.Status.SUSPENDED}:
            raise ValidationError("Only pending or suspended seller cases can be assigned for investigation.")
        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            reviewer = User.objects.select_for_update().get(pk=reviewer_id)
        except (User.DoesNotExist, ValueError, TypeError):
            raise ValidationError("Choose an existing ETG staff investigator.")
        if not reviewer.is_active or not reviewer.is_staff:
            raise ValidationError("The investigator must be an active ETG staff member.")
        if reviewer.pk == seller.user_id:
            raise ValidationError("A seller cannot investigate their own seller case.")
        if not has_explicit_shopping_supervisor_scope(reviewer) or reviewer.is_superuser:
            raise PermissionDenied("The investigator must hold explicit Shopping supervisor access.")

        review = SellerCaseReview.objects.select_for_update().filter(seller=seller).first()
        if review:
            previous_reviewer = review.reviewer
            review.reviewer = reviewer
            review.assigned_by = actor
            review.status = SellerCaseReview.Status.ASSIGNED
            review.findings = ""
            review.recommendation = ""
            review.submitted_at = None
            review.save()
            event_type = SellerCaseReviewEvent.EventType.REASSIGNED
            event_note = note or f"Reassigned from {previous_reviewer.get_username()}."
        else:
            review = SellerCaseReview.objects.create(
                seller=seller, reviewer=reviewer, assigned_by=actor,
            )
            event_type = SellerCaseReviewEvent.EventType.ASSIGNED
            event_note = note

        SellerCaseReviewEvent.objects.create(
            seller=seller, actor=actor, reviewer=reviewer,
            event_type=event_type, note=event_note,
        )
        from notifications.services import create_notification
        create_notification(
            reviewer,
            "Seller investigation assigned",
            f"The Group Owner assigned seller case #{seller.pk} ({seller.store_name}) to you. Review it in your ETG assigned investigations workspace.",
            notification_type="account",
            related_id=seller.pk,
            related_type="seller_case_review",
        )
        if event_type == SellerCaseReviewEvent.EventType.REASSIGNED and previous_reviewer.pk != reviewer.pk:
            create_notification(
                previous_reviewer,
                "Seller investigation reassigned",
                f"Seller case #{seller.pk} ({seller.store_name}) has been reassigned. It is no longer in your active investigation queue.",
                notification_type="account",
                related_id=seller.pk,
                related_type="seller_case_review",
            )
        return review


def submit_seller_case_findings(actor, seller_id, findings, recommendation):
    """Submit one investigation recommendation; never changes the seller's status."""
    if not getattr(actor, "is_authenticated", False) or not actor.is_active or not actor.is_staff:
        raise PermissionDenied("An active ETG staff account is required.")
    if not has_explicit_shopping_supervisor_scope(actor) or actor.is_superuser:
        raise PermissionDenied("Explicit Shopping supervisor access is required.")
    findings = (findings or "").strip()
    if not findings or len(findings) > 3000:
        raise ValidationError("Findings must contain 1 to 3,000 characters.")
    valid_recommendations = {choice[0] for choice in SellerCaseReview._meta.get_field("recommendation").choices}
    if recommendation not in valid_recommendations:
        raise ValidationError("Choose a valid recommendation.")

    with transaction.atomic():
        review = SellerCaseReview.objects.select_for_update().select_related("seller").get(seller_id=seller_id)
        if review.reviewer_id != actor.pk:
            raise PermissionDenied("Only the currently assigned investigator can submit findings.")
        if review.status != SellerCaseReview.Status.ASSIGNED:
            raise ValidationError("These findings have already been submitted or the case was reassigned.")
        if review.seller.user_id == actor.pk:
            raise PermissionDenied("A seller cannot investigate their own seller case.")
        review.findings = findings
        review.recommendation = recommendation
        review.status = SellerCaseReview.Status.SUBMITTED
        review.submitted_at = timezone.now()
        review.save()
        SellerCaseReviewEvent.objects.create(
            seller=review.seller, actor=actor, reviewer=actor,
            event_type=SellerCaseReviewEvent.EventType.SUBMITTED,
            note="Investigation findings submitted to the Group Owner.",
            findings_snapshot=findings,
            recommendation_snapshot=recommendation,
        )
        from django.contrib.auth import get_user_model
        from notifications.services import create_notification
        owner_model = get_user_model()
        for owner in owner_model.objects.filter(is_active=True, is_superuser=True):
            create_notification(
                owner,
                "Seller investigation findings submitted",
                f"The assigned investigator submitted findings for seller case #{review.seller_id} ({review.seller.store_name}). Review the private seller case file.",
                notification_type="account",
                related_id=review.seller_id,
                related_type="seller_case_review",
            )
        return review
