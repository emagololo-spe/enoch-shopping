from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from sellers.models import SellerAppeal, SellerAppealEvent, SellerProfile, SellerVerificationEvent
from users.access_control import division_group_name


User = get_user_model()


class StaffSellerCaseDetailTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="case-owner", email="case-owner@example.test", password="StrongPass!234"
        )
        self.viewer = User.objects.create_user(
            username="case-viewer", email="case-viewer@example.test",
            password="StrongPass!234", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name=division_group_name("shopping", "viewer"))
        self.viewer.groups.add(group)
        self.customer = User.objects.create_user(
            username="case-customer", email="case-customer@example.test", password="StrongPass!234"
        )
        self.seller_user = User.objects.create_user(
            username="case-seller", email="case-seller@example.test", password="StrongPass!234"
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Private Case Store",
            store_slug="private-case-store", status=SellerProfile.Status.SUSPENDED,
        )
        self.appeal = SellerAppeal.objects.create(
            seller=self.seller, submitted_by=self.seller_user,
            reason="Private appeal narrative for case detail.",
            evidence_reference="PRIVATE-CASE-45",
        )
        self.event = SellerAppealEvent.objects.create(
            appeal=self.appeal, actor=self.seller_user,
            previous_status="", new_status=SellerAppeal.Status.SUBMITTED,
            note="Seller submitted appeal.",
        )
        self.url = reverse("storefront:staff_seller_case_detail", args=[self.seller.pk])

    def test_group_owner_can_view_full_case_and_timeline(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Private Case Store")
        self.assertContains(response, "Private appeal narrative for case detail.")
        self.assertContains(response, "PRIVATE-CASE-45")
        self.assertContains(response, "Seller submitted appeal.")

    def test_shopping_viewer_cannot_view_private_case_detail(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_customer_cannot_view_private_case_detail(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_owner_gets_404_for_unknown_seller(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("storefront:staff_seller_case_detail", args=[999999]))
        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_case_detail_rejects_post_requests(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {"decision": "reinstate"})
        self.assertEqual(response.status_code, 405)
        self.seller.refresh_from_db()
        self.appeal.refresh_from_db()
        self.assertEqual(self.seller.status, SellerProfile.Status.SUSPENDED)
        self.assertEqual(self.appeal.status, SellerAppeal.Status.SUBMITTED)
