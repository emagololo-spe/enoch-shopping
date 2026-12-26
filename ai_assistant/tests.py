import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import AIProviderConfig, Conversation, Message
from .services import AIProviderUnavailable, generate_reply, provider_readiness


class ETGAIAssistantTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(username="ai-customer", email="ai-customer@example.test", password="Strong-test-password-123")
        self.other = User.objects.create_user(username="ai-other", email="ai-other@example.test", password="Strong-test-password-123")
        self.staff = User.objects.create_user(username="ai-staff", email="ai-staff@example.test", password="Strong-test-password-123", is_staff=True)
        self.conversation = Conversation.objects.create(owner=self.customer, division=Conversation.Division.MARKETPLACE)

    def test_workspace_requires_login(self):
        self.assertEqual(self.client.get(reverse("ai_assistant:workspace")).status_code, 302)

    def test_user_can_create_and_own_conversation(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("ai_assistant:workspace"), {"action": "new", "division": "finance"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Conversation.objects.filter(owner=self.customer, division="finance").count(), 1)

    def test_messages_are_private_and_saved_without_fake_ai_reply(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("ai_assistant:conversation", args=[self.conversation.pk]), {"action": "send", "content": "How does marketplace commission work?"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Message.objects.filter(conversation=self.conversation, role="user").count(), 1)
        self.assertEqual(Message.objects.filter(conversation=self.conversation, role="assistant").count(), 0)
        self.assertFalse(self.client.get(reverse("ai_assistant:conversation_api", args=[self.conversation.pk])).json()["ai_available"])

    def test_other_user_cannot_read_or_archive_conversation(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("ai_assistant:conversation", args=[self.conversation.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("ai_assistant:conversation_api", args=[self.conversation.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("ai_assistant:archive", args=[self.conversation.pk])).status_code, 404)

    def test_provider_settings_are_staff_only(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("ai_assistant:provider_settings")).status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("ai_assistant:provider_settings")).status_code, 200)

    def test_provider_metadata_never_claims_live_adapter(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Test LLM", "model_name": "model-x", "api_base_url": "https://api.example.test", "credential_reference": "ETG_AI_API_KEY"})
        self.assertEqual(response.status_code, 302)
        config = AIProviderConfig.objects.get()
        self.assertEqual(config.status, AIProviderConfig.Status.CREDENTIALS_PENDING)
        self.assertFalse(self.client.get(reverse("ai_assistant:provider_status_api")).json()["adapter_available"])
        self.assertNotIn("secret", config.credential_reference.lower())

    def test_invalid_provider_url_and_secret_reference_rejected(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Bad", "model_name": "x", "api_base_url": "http://127.0.0.1:8000", "credential_reference": "ETG_AI_API_KEY"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AIProviderConfig.objects.count(), 0)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Bad", "model_name": "x", "api_base_url": "https://api.example.test", "credential_reference": "actual-secret-value"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AIProviderConfig.objects.count(), 0)

    def test_empty_and_overlong_messages_rejected(self):
        self.client.force_login(self.customer)
        url = reverse("ai_assistant:conversation", args=[self.conversation.pk])
        self.client.post(url, {"action": "send", "content": "   "})
        self.client.post(url, {"action": "send", "content": "x" * 8001})
        self.assertEqual(Message.objects.filter(conversation=self.conversation).count(), 0)

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    @patch.dict("os.environ", {"ETG_AI_API_KEY": "test-only-key"})
    def test_provider_readiness_requires_allowlist_and_env_secret(self):
        config = AIProviderConfig.objects.create(name="Test", model_name="model-x", api_base_url="https://api.example.test/v1", credential_reference="ETG_AI_API_KEY")
        self.assertEqual(provider_readiness(config), (True, "Provider configuration is ready."))

    @override_settings(ETG_AI_ALLOWED_HOSTS=[])
    @patch.dict("os.environ", {"ETG_AI_API_KEY": "test-only-key"})
    def test_unallowlisted_host_is_never_called(self):
        AIProviderConfig.objects.create(name="Test", model_name="model-x", api_base_url="https://api.example.test/v1", credential_reference="ETG_AI_API_KEY")
        with self.assertRaises(AIProviderUnavailable):
            generate_reply(self.conversation)

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    @patch.dict("os.environ", {"ETG_AI_API_KEY": "test-only-key"})
    @patch("ai_assistant.services.urlopen")
    def test_provider_reply_is_stored_only_after_valid_response(self, mock_urlopen):
        AIProviderConfig.objects.create(name="Test", model_name="model-x", api_base_url="https://api.example.test/v1", credential_reference="ETG_AI_API_KEY")
        Message.objects.create(conversation=self.conversation, role=Message.Role.USER, content="Hello")
        class Response:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return json.dumps({"choices": [{"message": {"content": "Hello from the test provider."}}]}).encode()
        mock_urlopen.return_value = Response()
        self.client.force_login(self.customer)
        response = self.client.post(reverse("ai_assistant:conversation", args=[self.conversation.pk]), {"action": "send", "content": "Tell me about ETG"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Message.objects.filter(conversation=self.conversation, role=Message.Role.ASSISTANT).count(), 1)
        self.assertIn("Hello from the test provider.", Message.objects.get(conversation=self.conversation, role=Message.Role.ASSISTANT).content)
        mock_urlopen.assert_called_once()
