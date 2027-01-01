from types import SimpleNamespace
from django.test import SimpleTestCase

from .assistant_registry import ASSISTANTS, get_assistant, is_control_owner, list_assistants


class AssistantRegistryTests(SimpleTestCase):
    def test_twelve_specialist_assistants_are_registered_disabled(self):
        items = list_assistants()
        self.assertEqual(len(items), 12)
        self.assertEqual(len({item["key"] for item in items}), 12)
        self.assertTrue(all(item["enabled"] is False for item in items))
        self.assertTrue(all(item["mode"] == "read_only_and_draft" for item in items))

    def test_finance_and_marketing_do_not_receive_high_impact_capabilities(self):
        finance = get_assistant("finance")
        marketing = get_assistant("marketing")
        self.assertNotIn("transfer_money", finance.allowed_capabilities)
        self.assertNotIn("release_payout", finance.allowed_capabilities)
        self.assertNotIn("publish", marketing.allowed_capabilities)
        self.assertIn("transfer_money", finance.prohibited_actions)
        self.assertIn("publish", marketing.prohibited_actions)

    def test_owner_check_requires_exact_active_identity(self):
        owner = SimpleNamespace(pk=42, is_authenticated=True, is_active=True, is_superuser=False)
        superuser = SimpleNamespace(pk=43, is_authenticated=True, is_active=True, is_superuser=True)
        inactive = SimpleNamespace(pk=42, is_authenticated=True, is_active=False, is_superuser=True)
        self.assertTrue(is_control_owner(owner, 42))
        self.assertFalse(is_control_owner(superuser, 42))
        self.assertFalse(is_control_owner(inactive, 42))
        self.assertFalse(is_control_owner(owner, 0))


from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse


class AIControlCentreAccessTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(
            username="etg-ai-owner", password="Strong-test-password-123"
        )
        self.staff = User.objects.create_user(
            username="etg-ai-staff", password="Strong-test-password-123",
            is_staff=True, is_superuser=True,
        )

    @override_settings(ETG_AI_CONTROL_CENTRE_ENABLED=True)
    def test_only_exact_configured_owner_can_open_control_centre(self):
        url = reverse("etg_ai_control_centre")
        with override_settings(ETG_AI_CONTROL_OWNER_USER_ID=self.owner.pk):
            self.client.force_login(self.staff)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.force_login(self.owner)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Executive Assistant")
            self.assertContains(response, "remain disabled")

    @override_settings(ETG_AI_CONTROL_CENTRE_ENABLED=False, ETG_AI_CONTROL_OWNER_USER_ID=1)
    def test_control_centre_is_closed_when_feature_flag_is_off(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("etg_ai_control_centre")).status_code, 403)
