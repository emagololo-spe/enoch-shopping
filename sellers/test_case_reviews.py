from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from sellers.case_reviews import assign_seller_case_review, submit_seller_case_findings
from notifications.models import Notification
from sellers.models import SellerCaseReview, SellerCaseReviewEvent, SellerProfile
from users.access_control import division_group_name


User = get_user_model()


class SellerCaseReviewServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="case-owner", email="case-owner@example.test", password="StrongPass!234"
        )
        self.reviewer = User.objects.create_user(
            username="case-reviewer", email="reviewer@example.test",
            password="StrongPass!234", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name=division_group_name("shopping", "supervisor"))
        self.reviewer.groups.add(group)
        self.other_reviewer = User.objects.create_user(
            username="case-reviewer-2", email="reviewer2@example.test",
            password="StrongPass!234", is_staff=True,
        )
        self.other_reviewer.groups.add(group)
        self.unscoped = User.objects.create_user(
            username="unscoped-case-reviewer", email="unscoped@example.test",
            password="StrongPass!234", is_staff=True,
        )
        self.seller_user = User.objects.create_user(
            username="case-seller", email="seller@example.test", password="StrongPass!234"
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Case Review Store", store_slug="case-review-store",
            status=SellerProfile.Status.PENDING,
        )

    def test_group_owner_can_assign_authorised_shopping_supervisor(self):
        review = assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        self.assertEqual(review.reviewer, self.reviewer)
        self.assertEqual(review.status, SellerCaseReview.Status.ASSIGNED)
        self.assertEqual(
            SellerCaseReviewEvent.objects.filter(
                seller=self.seller, event_type=SellerCaseReviewEvent.EventType.ASSIGNED
            ).count(), 1
        )
        from notifications.models import Notification
        self.assertTrue(Notification.objects.filter(
            user=self.reviewer, related_type="seller_case_review",
            related_id=self.seller.pk, title="Seller investigation assigned",
        ).exists())

    def test_non_owner_cannot_assign_case(self):
        with self.assertRaises(PermissionDenied):
            assign_seller_case_review(self.reviewer, self.seller.pk, self.other_reviewer.pk)

    def test_assignment_notifies_investigator(self):
        assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        notification = Notification.objects.get(user=self.reviewer, related_type="seller_case_review")
        self.assertIn("assigned", notification.title.lower())

    def test_submission_notifies_group_owner(self):
        assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        submit_seller_case_findings(
            self.reviewer, self.seller.pk, "Reviewed the supplied information.", "reassess"
        )
        notification = Notification.objects.get(user=self.owner, related_type="seller_case_review")
        self.assertIn("submitted", notification.title.lower())

    def test_assignment_for_unknown_seller_returns_validation_error(self):
        with self.assertRaises(ValidationError):
            assign_seller_case_review(self.owner, 999999, self.reviewer.pk)

    def test_reviewer_requires_explicit_shopping_supervisor_scope(self):
        with self.assertRaises(PermissionDenied):
            assign_seller_case_review(self.owner, self.seller.pk, self.unscoped.pk)

    def test_global_group_admin_without_explicit_shopping_scope_is_not_an_investigator(self):
        from users.access_control import GLOBAL_ADMIN_GROUP
        global_group, _ = Group.objects.get_or_create(name=GLOBAL_ADMIN_GROUP)
        self.unscoped.groups.add(global_group)
        with self.assertRaises(PermissionDenied):
            assign_seller_case_review(self.owner, self.seller.pk, self.unscoped.pk)

    def test_seller_cannot_be_assigned_to_investigate_own_case(self):
        with self.assertRaises(ValidationError):
            assign_seller_case_review(self.owner, self.seller.pk, self.seller_user.pk)

    def test_verified_seller_cannot_be_queued_for_application_investigation(self):
        self.seller.status = SellerProfile.Status.VERIFIED
        self.seller.save(update_fields=["status"])
        with self.assertRaises(ValidationError):
            assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)

    def test_assigned_reviewer_can_submit_recommendation_without_changing_seller_status(self):
        assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        review = submit_seller_case_findings(
            self.reviewer, self.seller.pk,
            "Reviewed submitted business details and contact evidence.",
            "reassess",
        )
        self.seller.refresh_from_db()
        self.assertEqual(review.status, SellerCaseReview.Status.SUBMITTED)
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(
            SellerCaseReviewEvent.objects.filter(
                seller=self.seller, event_type=SellerCaseReviewEvent.EventType.SUBMITTED
            ).count(), 1
        )
        from notifications.models import Notification
        self.assertTrue(Notification.objects.filter(
            user=self.owner, related_type="seller_case_review",
            related_id=self.seller.pk, title="Seller investigation findings submitted",
        ).exists())

    def test_unassigned_supervisor_cannot_submit_findings(self):
        assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        with self.assertRaises(PermissionDenied):
            submit_seller_case_findings(
                self.other_reviewer, self.seller.pk, "I am not assigned.", "maintain"
            )

    def test_owner_reassignment_preserves_event_history_and_resets_findings(self):
        assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        submit_seller_case_findings(
            self.reviewer, self.seller.pk, "Initial investigation finding.", "reassess"
        )
        review = assign_seller_case_review(
            self.owner, self.seller.pk, self.other_reviewer.pk, "Independent second review."
        )
        self.assertEqual(review.reviewer, self.other_reviewer)
        self.assertEqual(review.status, SellerCaseReview.Status.ASSIGNED)
        self.assertEqual(review.findings, "")
        self.assertEqual(
            SellerCaseReviewEvent.objects.filter(seller=self.seller).count(), 3
        )
        prior_submission = SellerCaseReviewEvent.objects.get(
            seller=self.seller, event_type=SellerCaseReviewEvent.EventType.SUBMITTED
        )
        self.assertEqual(prior_submission.findings_snapshot, "Initial investigation finding.")
        self.assertEqual(prior_submission.recommendation_snapshot, "reassess")

    def test_case_review_events_reject_update_and_delete(self):
        assign_seller_case_review(self.owner, self.seller.pk, self.reviewer.pk)
        event = SellerCaseReviewEvent.objects.get(seller=self.seller)
        event.note = "Changed"
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()
