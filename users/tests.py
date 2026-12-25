from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase


User = get_user_model()


class UserRoleEscalationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="customer",
            email="customer@example.com",
            password="Strong-test-password-123",
            role=User.Role.CUSTOMER,
        )
        self.client.force_authenticate(user=self.user)

    def test_profile_update_cannot_change_role(self):
        response = self.client.patch(
            reverse("user-detail", kwargs={"pk": self.user.pk}),
            {"role": User.Role.ADMIN},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.CUSTOMER)

    def test_authenticated_user_cannot_create_accounts_through_viewset(self):
        response = self.client.post(
            reverse("user-list"),
            {
                "username": "attacker",
                "email": "attacker@example.com",
                "role": User.Role.ADMIN,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 405)

    def test_authenticated_user_cannot_delete_accounts_through_viewset(self):
        response = self.client.delete(
            reverse("user-detail", kwargs={"pk": self.user.pk}),
        )
        self.assertEqual(response.status_code, 405)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
