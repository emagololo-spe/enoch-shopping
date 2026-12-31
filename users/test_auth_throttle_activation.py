from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase


User = get_user_model()


@override_settings(
    DEBUG=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class AuthenticationThrottleActivationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="throttle-test-user",
            email="throttle-test@example.test",
            password="Strong-test-password-123",
        )

    def tearDown(self):
        cache.clear()

    def test_login_endpoint_enforces_declared_five_per_minute_limit(self):
        responses = [
            self.client.post(
                "/api/users/login/",
                {"identifier": "missing-user@example.test", "password": "wrong"},
                format="json",
            )
            for _ in range(6)
        ]
        self.assertEqual([response.status_code for response in responses[:5]], [400] * 5)
        self.assertEqual(responses[5].status_code, 429)

    def test_verification_request_enforces_declared_three_per_hour_limit(self):
        self.client.force_authenticate(user=self.user)
        responses = [
            self.client.post(
                "/api/users/verification/request-otp/",
                {"channel": "email"},
                format="json",
            )
            for _ in range(4)
        ]
        self.assertEqual([response.status_code for response in responses[:3]], [202] * 3)
        self.assertEqual(responses[3].status_code, 429)
