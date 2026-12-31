from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User


class AuthenticationThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.url = "/api/users/login/"

    def tearDown(self):
        cache.clear()

    def test_repeated_invalid_login_attempts_are_rate_limited(self):
        for attempt in range(5):
            response = self.client.post(
                self.url,
                {"identifier": "unknown@example.test", "password": "incorrect"},
                format="json",
            )
            self.assertEqual(response.status_code, 400, msg=f"attempt {attempt + 1}")

        limited = self.client.post(
            self.url,
            {"identifier": "unknown@example.test", "password": "incorrect"},
            format="json",
        )
        self.assertEqual(limited.status_code, 429)
