from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import CustomerVerificationCredential


User = get_user_model()


@override_settings(
    DEBUG=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class VerificationInputAndRotationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="verification-hardening-user",
            email="verification-hardening@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=self.user)

    def test_non_text_otp_is_rejected_without_server_error(self):
        requested = self.client.post(
            "/api/users/verification/request-otp/",
            {"channel": "email"},
            format="json",
        )
        self.assertEqual(requested.status_code, 202, requested.data)
        self.assertEqual(len(mail.outbox), 1)

        for code in ({"unexpected": "object"}, "1234567", "１２３４５６"):
            with self.subTest(code_type=type(code).__name__, code=str(code)[:12]):
                response = self.client.post(
                    "/api/users/verification/confirm-otp/",
                    {"purpose": "verify_email", "code": code},
                    format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_verified)

    def test_qr_verification_rejects_non_text_and_oversized_payloads(self):
        scanner = User.objects.create_user(
            username="verification-qr-scanner",
            email="verification-qr-scanner@example.test",
            password="Strong-test-password-123",
            role=User.Role.SELLER,
        )
        from sellers.models import SellerProfile
        SellerProfile.objects.create(
            user=scanner, store_name="Verification QR Seller",
            store_slug="verification-qr-seller",
            status=SellerProfile.Status.VERIFIED,
        )
        self.client.force_authenticate(user=scanner)

        for payload in ({"unexpected": "object"}, "x" * 257):
            with self.subTest(payload_type=type(payload).__name__):
                response = self.client.post(
                    "/api/users/verification/qr/verify/",
                    {"payload": payload},
                    format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)

    def test_refreshing_customer_qr_revokes_previous_credential(self):
        self.user.email_verified = True
        self.user.save(update_fields=["email_verified"])

        first = self.client.post("/api/users/verification/qr/refresh/", {}, format="json")
        self.assertEqual(first.status_code, 200, first.data)
        first_credential = CustomerVerificationCredential.objects.get(user=self.user)

        second = self.client.post("/api/users/verification/qr/refresh/", {}, format="json")
        self.assertEqual(second.status_code, 200, second.data)
        first_credential.refresh_from_db()

        self.assertIsNotNone(first_credential.revoked_at)
        active = CustomerVerificationCredential.objects.filter(
            user=self.user,
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        self.assertEqual(active.count(), 1)
        self.assertNotEqual(
            active.get().token_hash,
            first_credential.token_hash,
        )
