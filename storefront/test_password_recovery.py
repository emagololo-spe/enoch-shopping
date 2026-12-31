from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse


User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="security@example.test",
    PASSWORD_RESET_TIMEOUT=3600,
)
class StorefrontPasswordRecoveryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="recovery-customer",
            email="recovery@example.test",
            password="Old-Strong-password-123!",
            role=User.Role.CUSTOMER,
        )

    def test_login_page_links_to_password_recovery(self):
        response = self.client.get(reverse("storefront:login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("storefront:password_reset"))

    def test_password_reset_request_sends_secure_email(self):
        response = self.client.post(
            reverse("storefront:password_reset"),
            {"email": self.user.email},
        )
        self.assertRedirects(response, reverse("storefront:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("password-reset/", mail.outbox[0].body)
        self.assertIn(self.user.email, mail.outbox[0].to)

    def test_unknown_email_does_not_disclose_account_existence(self):
        response = self.client.post(
            reverse("storefront:password_reset"),
            {"email": "not-registered@example.test"},
        )
        self.assertRedirects(response, reverse("storefront:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_link_changes_password_and_allows_new_login(self):
        self.client.post(
            reverse("storefront:password_reset"),
            {"email": self.user.email},
        )
        self.assertEqual(len(mail.outbox), 1)
        link = next(
            line for line in mail.outbox[0].body.splitlines()
            if "/password-reset/" in line and "/set-password/" not in line
        )
        from urllib.parse import urlsplit
        path = urlsplit(link).path
        confirm = self.client.get(path, follow=True)
        self.assertEqual(confirm.status_code, 200)
        self.assertContains(confirm, "Choose a new password")
        active_path = confirm.wsgi_request.path
        response = self.client.post(active_path, {
            "new_password1": "New-Strong-password-456!",
            "new_password2": "New-Strong-password-456!",
        })
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-Strong-password-456!"))
        self.assertTrue(
            self.client.login(
                username=self.user.username,
                password="New-Strong-password-456!",
            )
        )

    def test_invalid_reset_token_shows_safe_expired_link_page(self):
        path = reverse(
            "storefront:password_reset_confirm",
            kwargs={"uidb64": "MQ", "token": "invalid-token"},
        )
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "invalid or expired")
        self.assertContains(response, reverse("storefront:password_reset"))
