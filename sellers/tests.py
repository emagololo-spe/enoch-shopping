from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import SellerProfile


User = get_user_model()


class SellerProfileSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="seller-one",
            email="seller-one@example.test",
            password="test-password-123",
        )
        self.client.force_authenticate(self.user)

    def test_new_seller_cannot_self_verify_or_set_commission(self):
        response = self.client.post(
            "/api/sellers/",
            {
                "store_name": "Pending Store",
                "store_slug": "pending-store",
                "status": SellerProfile.Status.VERIFIED,
                "commission_rate": "0.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        seller = SellerProfile.objects.get(user=self.user)
        self.assertEqual(seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(str(seller.commission_rate), "5.00")

    def test_seller_cannot_change_verification_or_commission(self):
        seller = SellerProfile.objects.create(
            user=self.user,
            store_name="My Store",
            store_slug="my-store",
        )
        response = self.client.patch(
            f"/api/sellers/{seller.pk}/",
            {
                "status": SellerProfile.Status.VERIFIED,
                "commission_rate": "0.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        seller.refresh_from_db()
        self.assertEqual(seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(str(seller.commission_rate), "5.00")

    def test_seller_cannot_edit_another_sellers_profile(self):
        other = User.objects.create_user(
            username="seller-two",
            email="seller-two@example.test",
            password="test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=other,
            store_name="Other Store",
            store_slug="other-store",
        )
        response = self.client.patch(
            f"/api/sellers/{seller.pk}/",
            {"description": "Hijacked"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        seller.refresh_from_db()
        self.assertEqual(seller.description, "")
