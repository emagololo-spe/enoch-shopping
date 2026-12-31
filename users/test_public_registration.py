from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User


class PublicCustomerRegistrationTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()
        self.url = "/api/users/register/"

    def test_valid_registration_creates_customer_and_logs_in(self):
        response = self.client.post(self.url, {
            "email": "New.Customer@example.test",
            "name": "New Customer",
            "password": "Very-Strong!Customer-Password-2026",
        }, format="json")

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="new.customer@example.test")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_invalid_email_is_rejected(self):
        response = self.client.post(self.url, {
            "email": "not-an-email",
            "password": "Very-Strong!Customer-Password-2026",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_weak_password_is_rejected_by_configured_validators(self):
        response = self.client.post(self.url, {
            "email": "weak@example.test",
            "name": "Weak Password",
            "password": "password",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user(
            username="existing-customer",
            email="existing@example.test",
            password="Very-Strong!Existing-Password-2026",
        )
        response = self.client.post(self.url, {
            "email": "EXISTING@example.test",
            "name": "Another Customer",
            "password": "Very-Strong!Another-Password-2026",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.filter(email__iexact="existing@example.test").count(), 1)

    def test_registration_rejects_non_text_fields(self):
        response = self.client.post(self.url, {
            "email": ["customer@example.test"],
            "name": "Customer",
            "password": "Very-Strong!Customer-Password-2026",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_registration_cannot_assign_staff_or_admin_role(self):
        response = self.client.post(self.url, {
            "email": "customer-role@example.test",
            "name": "Customer Role",
            "password": "Very-Strong!Customer-Password-2026",
            "role": "admin",
            "is_staff": True,
            "is_superuser": True,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="customer-role@example.test")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
