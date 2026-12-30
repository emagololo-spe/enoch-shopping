from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from sellers.models import SellerCaseReview, SellerProfile
from users.access_control import division_group_name


User = get_user_model()


class SellerCaseReviewWorkspaceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="workspace-owner", email="owner-workspace@example.test", password="StrongPass!234"
        )
        self.reviewer = User.objects.create_user(
            username="workspace-reviewer", email="reviewer-workspace@example.test",
            password="StrongPass!234", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name=division_group_name("shopping", "supervisor"))
        self.reviewer.groups.add(group)
        self.unassigned = User.objects.create_user(
            username="workspace-unassigned", email="unassigned@example.test",
            password="StrongPass!234", is_staff=True,
        )
        self.unassigned.groups.add(group)
        self.seller_user = User.objects.create_user(
            username="workspace-seller", email="seller-workspace@example.test", password="StrongPass!234"
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Workspace Seller", store_slug="workspace-seller",
            status=SellerProfile.Status.PENDING,
        )
        self.owner_case_url = reverse(
            "storefront:staff_seller_case_detail", args=[self.seller.pk]
        )
        self.assigned_queue_url = reverse("storefront:staff_assigned_seller_cases")
        self.assigned_detail_url = reverse(
            "storefront:staff_assigned_seller_case_detail", args=[self.seller.pk]
        )

    def test_group_owner_can_assign_case_from_private_case_file(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("storefront:staff_assign_seller_case_review", args=[self.seller.pk]),
            {"reviewer_id": self.reviewer.pk, "note": "Please independently check the application."},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            SellerCaseReview.objects.get(seller=self.seller).reviewer_id, self.reviewer.pk
        )

    def test_assigned_reviewer_sees_only_their_own_case_queue(self):
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=self.reviewer, assigned_by=self.owner
        )
        self.client.force_login(self.reviewer)
        response = self.client.get(self.assigned_queue_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Workspace Seller")
        self.assertEqual(len(response.context["reviews"]), 1)

    def test_unassigned_supervisor_cannot_open_case_detail(self):
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=self.reviewer, assigned_by=self.owner
        )
        self.client.force_login(self.unassigned)
        self.assertEqual(self.client.get(self.assigned_detail_url).status_code, 404)

    def test_assigned_reviewer_can_submit_findings_but_not_change_seller_status(self):
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=self.reviewer, assigned_by=self.owner
        )
        self.client.force_login(self.reviewer)
        response = self.client.post(self.assigned_detail_url, {
            "findings": "Reviewed the business and contact evidence.",
            "recommendation": "reassess",
        })
        self.assertEqual(response.status_code, 302)
        self.seller.refresh_from_db()
        review = SellerCaseReview.objects.get(seller=self.seller)
        self.assertEqual(self.seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(review.status, SellerCaseReview.Status.SUBMITTED)

    def test_group_owner_cannot_use_investigator_submission_page(self):
        SellerCaseReview.objects.create(
            seller=self.seller, reviewer=self.reviewer, assigned_by=self.owner
        )
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.assigned_queue_url).status_code, 403)

    def test_dashboard_shows_investigation_link_only_to_eligible_supervisor(self):
        self.client.force_login(self.reviewer)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/business-os/my-seller-investigations/")
        self.unassigned.groups.clear()
        self.client.force_login(self.unassigned)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertNotContains(response, "/business-os/my-seller-investigations/")

    def test_dashboard_links_authorised_investigator_to_assigned_queue(self):
        self.client.force_login(self.reviewer)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Seller Investigations")
        self.assertContains(response, self.assigned_queue_url)

    def test_dashboard_does_not_advertise_investigation_queue_to_unscoped_staff(self):
        self.unassigned.groups.clear()
        self.client.force_login(self.unassigned)
        response = self.client.get(reverse("storefront:etg_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "My Seller Investigations")
