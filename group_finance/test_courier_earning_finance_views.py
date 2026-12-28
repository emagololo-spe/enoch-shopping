from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APITestCase


class CourierEarningFinanceQueueAccessTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(
            username="courier-finance-viewer", email="courier-finance-viewer@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.viewer.groups.add(
            Group.objects.create(name="ETG:DIVISION:finance:supervisor")
        )
        self.unscoped = User.objects.create_user(
            username="courier-finance-unscoped", email="courier-finance-unscoped@example.test",
            password="strong-test-password", is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="courier-finance-customer", email="courier-finance-customer@example.test",
            password="strong-test-password",
        )

    def test_finance_supervisor_can_read_courier_earning_queue(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get("/api/admin/group-finance/courier-earnings/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["results"], [])

    def test_unscoped_staff_and_customer_cannot_read_courier_queue(self):
        for user in (self.unscoped, self.customer):
            self.client.force_authenticate(user)
            response = self.client.get("/api/admin/group-finance/courier-earnings/")
            self.assertEqual(response.status_code, 403)
