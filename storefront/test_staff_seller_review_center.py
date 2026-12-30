from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from sellers.models import SellerAppeal, SellerProfile, SellerVerificationEvent
from users.access_control import division_group_name


User = get_user_model()


class StaffSellerReviewCentreTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="group-owner", email="owner@example.test", password="StrongPass!234"
        )
        self.viewer = User.objects.create_user(
            username="shopping-viewer", email="viewer@example.test", password="StrongPass!234",
            is_staff=True,
        )
        viewer_group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "viewer")
        )
        self.viewer.groups.add(viewer_group)
        self.customer = User.objects.create_user(
            username="customer-user", email="customer@example.test", password="StrongPass!234"
        )
        self.pending_seller_user = User.objects.create_user(
            username="pending-seller", email="pending@example.test", password="StrongPass!234"
        )
        self.pending_seller = SellerProfile.objects.create(
            user=self.pending_seller_user, store_name="Pending Store",
            store_slug="pending-store", status=SellerProfile.Status.PENDING,
        )
        SellerVerificationEvent.objects.create(
            seller=self.pending_seller, actor=self.owner,
            previous_status="", new_status=SellerProfile.Status.PENDING,
            reason="Confidential internal verification note.",
        )
        self.suspended_user = User.objects.create_user(
            username="suspended-seller", email="suspended@example.test", password="StrongPass!234"
        )
        self.suspended_seller = SellerProfile.objects.create(
            user=self.suspended_user, store_name="Suspended Store",
            store_slug="suspended-store", status=SellerProfile.Status.SUSPENDED,
        )
        self.appeal = SellerAppeal.objects.create(
            seller=self.suspended_seller, submitted_by=self.suspended_user,
            reason="Please review the suspension decision.", evidence_reference="CASE-123",
        )
        self.url = reverse("storefront:staff_seller_review_center")

    def test_shopping_viewer_can_see_application_queue_but_not_private_appeal(self):
        self.client.force_login(self.viewer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending Store")
        self.assertContains(response, "Suspended Store")
        self.assertNotContains(response, "Please review the suspension decision.")
        self.assertNotContains(response, "CASE-123")
        self.assertNotContains(response, "Confidential internal verification note.")
        self.assertNotContains(response, "Open private case file")

    def test_group_owner_can_see_open_appeal_details(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please review the suspension decision.")
        self.assertContains(response, "CASE-123")
        self.assertContains(response, "Open seller appeals")

    def test_staff_without_shopping_scope_is_denied(self):
        staff = User.objects.create_user(
            username="unscoped-staff", email="unscoped@example.test",
            password="StrongPass!234", is_staff=True,
        )
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_customer_is_denied(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_review_page_is_read_only_and_does_not_change_seller_or_appeal(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {"decision": "reinstate", "seller_id": self.suspended_seller.pk})
        self.assertEqual(response.status_code, 405)
        self.pending_seller.refresh_from_db()
        self.suspended_seller.refresh_from_db()
        self.appeal.refresh_from_db()
        self.assertEqual(self.pending_seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(self.suspended_seller.status, SellerProfile.Status.SUSPENDED)
        self.assertEqual(self.appeal.status, SellerAppeal.Status.SUBMITTED)

    def test_search_filters_seller_queues(self):
        self.client.force_login(self.viewer)
        response = self.client.get(self.url, {"q": "Pending Store"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending Store")
        self.assertNotContains(response, "Suspended Store")

    def test_search_input_is_bounded(self):
        self.client.force_login(self.viewer)
        response = self.client.get(self.url, {"q": "x" * 500})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["search_query"]), 100)

    def test_review_center_rejects_post_requests(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {"decision": "reinstate"})
        self.assertEqual(response.status_code, 405)
