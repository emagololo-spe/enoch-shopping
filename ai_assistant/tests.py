import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse

from .models import AI_DATA_CONSENT_VERSION, AIDataConsent, AIProviderConfig, Conversation, Message
from .services import (
    AIProviderUnavailable, build_public_marketplace_context, generate_reply, provider_readiness,
)
from catalog.models import Category, Product
from sellers.models import SellerProfile


class ETGAIAssistantTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(username="ai-customer", email="ai-customer@example.test", password="Strong-test-password-123")
        self.other = User.objects.create_user(username="ai-other", email="ai-other@example.test", password="Strong-test-password-123")
        self.staff = User.objects.create_user(username="ai-staff", email="ai-staff@example.test", password="Strong-test-password-123", is_staff=True)
        from django.contrib.auth.models import Group
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:ai-automation:owner"))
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

    def test_provider_request_is_blocked_without_user_consent(self):
        AIProviderConfig.objects.create(
            name="Test",
            model_name="model-x",
            api_base_url="https://api.example.test/v1",
            credential_reference="ETG_AI_PROVIDER_API_KEY",
        )
        with patch("ai_assistant.services.build_opener") as mock_build_opener:
            with self.assertRaises(AIProviderUnavailable):
                generate_reply(self.conversation)
        mock_build_opener.assert_not_called()

    def test_user_can_grant_and_revoke_external_ai_consent(self):
        self.client.force_login(self.customer)
        url = reverse("ai_assistant:conversation", args=[self.conversation.pk])
        denied = self.client.post(url, {"action": "grant_ai_consent"})
        self.assertEqual(denied.status_code, 302)
        self.assertFalse(AIDataConsent.objects.filter(user=self.customer).exists())

        granted = self.client.post(url, {
            "action": "grant_ai_consent",
            "consent_confirmed": "yes",
        })
        self.assertEqual(granted.status_code, 302)
        consent = AIDataConsent.objects.get(user=self.customer)
        self.assertTrue(consent.is_current)
        self.assertTrue(self.client.get(
            reverse("ai_assistant:conversation_api", args=[self.conversation.pk])
        ).json()["external_ai_consent"])

        revoked = self.client.post(url, {"action": "revoke_ai_consent"})
        self.assertEqual(revoked.status_code, 302)
        consent.refresh_from_db()
        self.assertIsNotNone(consent.revoked_at)
        self.assertFalse(consent.is_current)
        self.assertFalse(self.client.get(
            reverse("ai_assistant:conversation_api", args=[self.conversation.pk])
        ).json()["external_ai_consent"])

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    def test_provider_readiness_rejects_general_application_secrets(self):
        from .services import provider_readiness
        config = AIProviderConfig.objects.create(
            name="Unsafe reference", model_name="model-x",
            api_base_url="https://api.example.test/v1",
            credential_reference="SECRET_KEY",
        )
        with patch.dict("os.environ", {"SECRET_KEY": "must-not-be-forwarded"}):
            ready, reason = provider_readiness(config)
        self.assertFalse(ready)
        self.assertIn("environment-variable name", reason)

    def test_provider_settings_require_exact_configured_owner_identity(self):
        from django.contrib.auth import get_user_model
        ordinary_staff = get_user_model().objects.create_user(
            username="ai-ordinary-staff", email="ai-ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("ai_assistant:provider_settings")).status_code, 302)
        self.client.force_login(ordinary_staff)
        with override_settings(ETG_AI_CONTROL_OWNER_USER_ID=self.staff.pk):
            self.assertEqual(self.client.get(reverse("ai_assistant:provider_settings")).status_code, 302)
            self.assertEqual(self.client.get(reverse("ai_assistant:provider_status_api")).status_code, 302)
            self.client.force_login(self.staff)
            self.assertEqual(self.client.get(reverse("ai_assistant:provider_settings")).status_code, 200)
            self.assertEqual(self.client.get(reverse("ai_assistant:provider_status_api")).status_code, 200)
        self.client.force_login(self.staff)
        with override_settings(ETG_AI_CONTROL_OWNER_USER_ID=0):
            self.assertEqual(self.client.get(reverse("ai_assistant:provider_settings")).status_code, 302)

    def test_provider_metadata_never_claims_live_adapter(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Test LLM", "model_name": "model-x", "api_base_url": "https://api.example.test", "credential_reference": "ETG_AI_PROVIDER_API_KEY"})
        self.assertEqual(response.status_code, 302)
        config = AIProviderConfig.objects.get()
        self.assertEqual(config.status, AIProviderConfig.Status.CREDENTIALS_PENDING)
        self.assertFalse(self.client.get(reverse("ai_assistant:provider_status_api")).json()["adapter_available"])
        self.assertNotIn("secret", config.credential_reference.lower())

    def test_invalid_provider_url_and_secret_reference_rejected(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Bad", "model_name": "x", "api_base_url": "http://127.0.0.1:8000", "credential_reference": "ETG_AI_PROVIDER_API_KEY"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AIProviderConfig.objects.count(), 0)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Bad", "model_name": "x", "api_base_url": "https://api.example.test", "credential_reference": "actual-secret-value"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AIProviderConfig.objects.count(), 0)
        response = self.client.post(reverse("ai_assistant:provider_settings"), {"name": "Bad", "model_name": "x", "api_base_url": "https://api.example.test:not-a-port/v1", "credential_reference": "ETG_AI_PROVIDER_API_KEY"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AIProviderConfig.objects.count(), 0)

    def test_empty_and_overlong_messages_rejected(self):
        self.client.force_login(self.customer)
        url = reverse("ai_assistant:conversation", args=[self.conversation.pk])
        self.client.post(url, {"action": "send", "content": "   "})
        self.client.post(url, {"action": "send", "content": "x" * 8001})
        self.assertEqual(Message.objects.filter(conversation=self.conversation).count(), 0)

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    def test_provider_endpoint_is_rebuilt_from_allowlist_and_fixed_api_path(self):
        from .services import _validated_provider_endpoint
        config = AIProviderConfig(
            model_name="model-x",
            api_base_url="https://api.example.test/v1",
        )
        endpoint, reason = _validated_provider_endpoint(config)
        self.assertEqual(reason, "")
        self.assertEqual(endpoint, "https://api.example.test/v1/chat/completions")
        config.api_base_url = "https://api.example.test/v1?next=https://127.0.0.1"
        endpoint, reason = _validated_provider_endpoint(config)
        self.assertIsNone(endpoint)
        self.assertTrue(reason)

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    @patch.dict("os.environ", {"ETG_AI_PROVIDER_API_KEY": "test-only-key"})
    def test_provider_readiness_requires_allowlist_and_env_secret(self):
        config = AIProviderConfig.objects.create(name="Test", model_name="model-x", api_base_url="https://api.example.test/v1", credential_reference="ETG_AI_PROVIDER_API_KEY")
        self.assertEqual(provider_readiness(config), (True, "Provider configuration is ready."))

    @override_settings(ETG_AI_ALLOWED_HOSTS=[])
    @patch.dict("os.environ", {"ETG_AI_PROVIDER_API_KEY": "test-only-key"})
    def test_unallowlisted_host_is_never_called(self):
        AIProviderConfig.objects.create(name="Test", model_name="model-x", api_base_url="https://api.example.test/v1", credential_reference="ETG_AI_PROVIDER_API_KEY")
        with self.assertRaises(AIProviderUnavailable):
            generate_reply(self.conversation)

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    @patch.dict("os.environ", {"ETG_AI_PROVIDER_API_KEY": "test-only-key"})
    @patch("ai_assistant.services.build_opener")
    def test_provider_reply_is_stored_only_after_valid_response(self, mock_build_opener):
        AIProviderConfig.objects.create(name="Test", model_name="model-x", api_base_url="https://api.example.test/v1", credential_reference="ETG_AI_PROVIDER_API_KEY")
        AIDataConsent.objects.create(
            user=self.customer,
            consent_version=AI_DATA_CONSENT_VERSION,
            granted_at=timezone.now(),
        )
        Message.objects.create(conversation=self.conversation, role=Message.Role.USER, content="Hello")
        class Response:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return json.dumps({"choices": [{"message": {"content": "Hello from the test provider."}}]}).encode()
        mock_build_opener.return_value.open.return_value = Response()
        self.client.force_login(self.customer)
        response = self.client.post(reverse("ai_assistant:conversation", args=[self.conversation.pk]), {"action": "send", "content": "Tell me about ETG"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Message.objects.filter(conversation=self.conversation, role=Message.Role.ASSISTANT).count(), 1)
        self.assertIn("Hello from the test provider.", Message.objects.get(conversation=self.conversation, role=Message.Role.ASSISTANT).content)
        mock_build_opener.assert_called_once()
        handler = mock_build_opener.call_args.args[0]
        self.assertIsNone(handler().redirect_request(None, None, 302, "Found", {}, "https://other.example.test/"))

    @override_settings(ETG_AI_ALLOWED_HOSTS=["api.example.test"])
    @patch.dict("os.environ", {"ETG_AI_PROVIDER_API_KEY": "test-only-key"})
    def test_provider_readiness_rejects_malformed_port_without_server_error(self):
        config = AIProviderConfig.objects.create(
            name="Test", model_name="model-x",
            api_base_url="https://api.example.test:not-a-port/v1",
            credential_reference="ETG_AI_PROVIDER_API_KEY",
        )
        ready, reason = provider_readiness(config)
        self.assertFalse(ready)
        self.assertIn("invalid", reason.lower())


class ETGAIPublicMarketplaceContextTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username="catalog-ai-user",
            email="catalog-ai-user@example.test",
            password="Strong-test-password-123",
        )
        self.conversation = Conversation.objects.create(
            owner=self.user,
            division=Conversation.Division.MARKETPLACE,
        )
        self.category = Category.objects.create(name="Solar Equipment", slug="solar-equipment")
        self.verified_user = User.objects.create_user(
            username="verified-ai-seller",
            email="verified-ai-seller@example.test",
            password="Strong-test-password-123",
        )
        self.verified_seller = SellerProfile.objects.create(
            user=self.verified_user,
            store_name="Verified Solar Store",
            store_slug="verified-solar-store",
            status=SellerProfile.Status.VERIFIED,
        )
        self.pending_user = User.objects.create_user(
            username="pending-ai-seller",
            email="pending-ai-seller@example.test",
            password="Strong-test-password-123",
        )
        self.pending_seller = SellerProfile.objects.create(
            user=self.pending_user,
            store_name="Pending Solar Store",
            store_slug="pending-solar-store",
        )

    def make_product(self, name, slug, sku, seller=None, status=Product.Status.ACTIVE):
        return Product.objects.create(
            name=name,
            slug=slug,
            description="Solar panel for home power",
            category=self.category,
            seller=seller,
            sku=sku,
            price="250000.00",
            currency="UGX",
            stock_quantity=3,
            status=status,
        )

    def test_context_contains_only_active_platform_and_verified_seller_products(self):
        self.make_product("Platform Solar Panel", "platform-solar-panel", "AI-SOLAR-001")
        self.make_product("Verified Solar Panel", "verified-solar-panel", "AI-SOLAR-002", self.verified_seller)
        self.make_product("Pending Seller Solar Panel", "pending-solar-panel", "AI-SOLAR-003", self.pending_seller)
        self.make_product("Draft Solar Panel", "draft-solar-panel", "AI-SOLAR-004", status=Product.Status.DRAFT)

        context = build_public_marketplace_context(
            self.conversation,
            "Find solar panel options",
        )

        self.assertIn("Platform Solar Panel", context)
        self.assertIn("Verified Solar Panel", context)
        self.assertNotIn("Pending Seller Solar Panel", context)
        self.assertNotIn("Draft Solar Panel", context)
        self.assertNotIn("AI-SOLAR-", context)
        self.assertNotIn("stock_quantity", context.lower())
        self.assertNotIn("availability: 3", context.lower())

    def test_inactive_category_and_unmatched_queries_return_no_context(self):
        self.category.is_active = False
        self.category.save(update_fields=["is_active"])
        self.make_product("Inactive Category Solar", "inactive-category-solar", "AI-SOLAR-005")
        self.assertEqual(
            build_public_marketplace_context(self.conversation, "solar panel"),
            "",
        )
        self.category.is_active = True
        self.category.save(update_fields=["is_active"])
        self.assertEqual(
            build_public_marketplace_context(self.conversation, "rare unrelated telescope"),
            "",
        )

    def test_other_divisions_never_receive_marketplace_context(self):
        self.make_product("Platform Solar Panel", "platform-solar-panel-2", "AI-SOLAR-006")
        self.conversation.division = Conversation.Division.FINANCE
        self.conversation.save(update_fields=["division"])
        self.assertEqual(
            build_public_marketplace_context(self.conversation, "solar panel"),
            "",
        )
