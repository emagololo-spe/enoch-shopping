from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from unittest.mock import patch
import time


User = get_user_model()


class ETGBlackSiteAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="blacksite-owner", email="blacksite-owner@example.test",
            password="Strong-test-password-123", is_active=True,
        )
        self.staff = User.objects.create_user(
            username="blacksite-staff", email="blacksite-staff@example.test",
            password="Strong-test-password-123", is_staff=True, is_superuser=True,
        )
        self.url = reverse("etg_black_site_dashboard")

    @override_settings(ALLOWED_HOSTS=["testserver"])
    @patch.dict("os.environ", {"ETG_BLACKSITE_ENABLED": "false", "ETG_BLACKSITE_OWNER_USER_ID": "1"})
    def test_feature_is_disabled_by_default(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    @patch.dict("os.environ", {"ETG_BLACKSITE_ENABLED": "true", "ETG_BLACKSITE_OWNER_USER_ID": "1"})
    def test_owner_without_recent_mfa_is_denied(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    @patch.dict("os.environ", {"ETG_BLACKSITE_ENABLED": "true", "ETG_BLACKSITE_OWNER_USER_ID": "1"})
    def test_non_owner_superuser_is_denied_even_with_mfa_session_marker(self):
        self.client.force_login(self.staff)
        session = self.client.session
        session["etg_mfa_verified_at"] = int(time.time())
        session.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    @patch.dict("os.environ", {"ETG_BLACKSITE_ENABLED": "true", "ETG_BLACKSITE_OWNER_USER_ID": "1"})
    def test_owner_with_recent_server_session_mfa_marker_can_view_read_only_dashboard(self):
        self.client.force_login(self.owner)
        session = self.client.session
        session["etg_mfa_verified_at"] = int(time.time())
        session.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Security operations overview")

    @patch.dict("os.environ", {"ETG_BLACKSITE_ENABLED": "true", "ETG_BLACKSITE_OWNER_USER_ID": "1"})
    def test_stale_mfa_session_marker_is_denied(self):
        self.client.force_login(self.owner)
        session = self.client.session
        session["etg_mfa_verified_at"] = int(time.time()) - 601
        session.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
