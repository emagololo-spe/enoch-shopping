from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from users.access_control import division_group_name
from users.models import User
from .models import SellerProfile


class SellerDirectoryVisibilityTests(TestCase):
    def setUp(self):
        self.public_client = APIClient()
        self.owner = User.objects.create_user(
            username="pending-store-owner",
            email="pending-store-owner@example.test",
            password="Strong-password-2026!",
        )
        self.other = User.objects.create_user(
            username="verified-store-owner",
            email="verified-store-owner@example.test",
            password="Strong-password-2026!",
        )
        self.pending = SellerProfile.objects.create(
            user=self.owner,
            store_name="Pending Seller Store",
            store_slug="pending-seller-store",
        )
        self.verified = SellerProfile.objects.create(
            user=self.other,
            store_name="Verified Seller Store",
            store_slug="verified-seller-store",
            status=SellerProfile.Status.VERIFIED,
        )

    def test_public_directory_only_lists_verified_sellers(self):
        response = self.public_client.get("/api/sellers/")
        self.assertEqual(response.status_code, 200)
        rows = response.data.get("results", response.data) if isinstance(response.data, dict) else response.data
        ids = {row["id"] for row in rows}
        self.assertEqual(ids, {self.verified.pk})

    def test_public_user_cannot_open_pending_seller_profile(self):
        response = self.public_client.get(f"/api/sellers/{self.pending.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_pending_seller_can_view_own_profile(self):
        self.public_client.force_authenticate(self.owner)
        response = self.public_client.get(f"/api/sellers/{self.pending.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], SellerProfile.Status.PENDING)

    def test_shopping_viewer_can_review_pending_seller_profiles(self):
        staff = User.objects.create_user(
            username="shopping-viewer",
            email="shopping-viewer@example.test",
            password="Strong-password-2026!",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "viewer")
        )
        staff.groups.add(group)
        self.public_client.force_authenticate(staff)
        response = self.public_client.get(f"/api/sellers/{self.pending.pk}/")
        self.assertEqual(response.status_code, 200)
