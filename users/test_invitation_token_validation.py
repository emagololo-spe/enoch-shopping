from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from .etg_invitations import accept_staff_invitation


class StaffInvitationMalformedTokenTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="verified-invitee",
            email="verified-invitee@example.test",
            password="Strong-test-password-123",
            email_verified=True,
        )

    def test_non_text_invitation_tokens_return_validation_error(self):
        for token in (None, {}, [], 123):
            with self.subTest(token=token):
                with self.assertRaises(ValidationError):
                    accept_staff_invitation(user=self.user, token=token)

    def test_oversized_invitation_token_returns_validation_error(self):
        with self.assertRaises(ValidationError):
            accept_staff_invitation(user=self.user, token="x" * 129)
