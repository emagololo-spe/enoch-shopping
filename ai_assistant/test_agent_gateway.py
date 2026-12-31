import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.cache import cache
from django.urls import reverse

from .agent_gateway import discover_capabilities, search_public_catalogue
from .models import AgentGatewayAuditEvent


class ETGAgentGatewayAPITests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="agent-gateway-customer",
            email="agent-gateway-customer@example.test",
            password="Strong-test-password-123",
        )

    def test_capability_discovery_requires_login(self):
        response = self.client.get(reverse("ai_assistant:agent_capabilities_api"))
        self.assertEqual(response.status_code, 302)

    def test_authenticated_user_discovers_only_read_only_capability(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("ai_assistant:agent_capabilities_api"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["X-ETG-Request-ID"])
        event = AgentGatewayAuditEvent.objects.get(request_id=response["X-ETG-Request-ID"])
        self.assertEqual(event.actor, self.customer)
        self.assertEqual(event.action, "capabilities.discover")
        self.assertEqual(event.outcome, AgentGatewayAuditEvent.Outcome.SUCCESS)
        data = response.json()
        self.assertEqual(data["mode"], "read_only")
        self.assertEqual(
            [item["name"] for item in data["capabilities"]],
            ["marketplace.catalogue.search"],
        )
        self.assertFalse(data["safety"]["can_create_orders"])
        self.assertFalse(data["safety"]["can_charge_or_transfer_money"])

    def test_invoke_rejects_unknown_capability(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("ai_assistant:agent_invoke_api"),
            data=json.dumps({"action": "finance.payout.send", "query": "anything"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        event = AgentGatewayAuditEvent.objects.latest("pk")
        self.assertEqual(event.action, "capability.denied")
        self.assertEqual(event.outcome, AgentGatewayAuditEvent.Outcome.REJECTED)
        self.assertEqual(event.response_status, 403)

    def test_invoke_rejects_malformed_json_and_short_query(self):
        self.client.force_login(self.customer)
        url = reverse("ai_assistant:agent_invoke_api")
        malformed = self.client.post(url, data="{", content_type="application/json")
        self.assertEqual(malformed.status_code, 400)
        short_query = self.client.post(
            url,
            data=json.dumps({"action": "marketplace.catalogue.search", "query": "x"}),
            content_type="application/json",
        )
        self.assertEqual(short_query.status_code, 400)

    def test_invoke_rejects_extra_fields_non_text_and_oversized_body(self):
        self.client.force_login(self.customer)
        url = reverse("ai_assistant:agent_invoke_api")
        extra = self.client.post(
            url,
            data=json.dumps({"action": "marketplace.catalogue.search", "query": "solar panel", "user_id": 1}),
            content_type="application/json",
        )
        self.assertEqual(extra.status_code, 400)
        non_text = self.client.post(
            url,
            data=json.dumps({"action": "marketplace.catalogue.search", "query": ["solar", "panel"]}),
            content_type="application/json",
        )
        self.assertEqual(non_text.status_code, 400)
        oversized = self.client.post(
            url,
            data=json.dumps({"action": "marketplace.catalogue.search", "query": "a" * 5000}),
            content_type="application/json",
        )
        self.assertEqual(oversized.status_code, 413)


    def test_agent_invoke_is_rate_limited_per_authenticated_user(self):
        self.client.force_login(self.customer)
        url = reverse("ai_assistant:agent_invoke_api")
        payload = json.dumps({
            "action": "marketplace.catalogue.search",
            "query": "solar panel",
        })
        for _ in range(60):
            response = self.client.post(url, data=payload, content_type="application/json")
            self.assertEqual(response.status_code, 200)
        limited = self.client.post(url, data=payload, content_type="application/json")
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()["error"], "AI agent request limit reached. Please try again later.")

    def test_invoke_returns_public_catalogue_results_without_private_fields(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("ai_assistant:agent_invoke_api"),
            data=json.dumps({"action": "marketplace.catalogue.search", "query": "solar panel"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["read_only"])
        self.assertEqual(data["action"], "marketplace.catalogue.search")
        self.assertTrue(response["X-ETG-Request-ID"])
        event = AgentGatewayAuditEvent.objects.get(request_id=response["X-ETG-Request-ID"])
        self.assertEqual(event.actor, self.customer)
        self.assertEqual(event.action, "marketplace.catalogue.search")
        self.assertEqual(event.outcome, AgentGatewayAuditEvent.Outcome.SUCCESS)
        self.assertEqual(event.result_count, data["count"])
        self.assertNotIn("solar panel", str(event.__dict__))
        self.assertIn("results", data)
        self.assertNotIn("customer_email", data)
        self.assertNotIn("phone_number", data)


class ETGAgentGatewayServiceTests(TestCase):
    def test_gateway_audit_events_are_append_only_through_model(self):
        event = AgentGatewayAuditEvent.objects.create(
            request_id="a1d9f6e3-0c6e-4e51-bb21-5f77a0c6f913",
            action="marketplace.catalogue.search",
            outcome=AgentGatewayAuditEvent.Outcome.SUCCESS,
            response_status=200,
            result_count=2,
        )
        event.action = "changed"
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()

    def test_capability_discovery_returns_independent_copies(self):
        first = discover_capabilities()
        first[0]["name"] = "changed"
        self.assertEqual(discover_capabilities()[0]["name"], "marketplace.catalogue.search")

    def test_public_catalogue_search_validates_query(self):
        with self.assertRaises(ValueError):
            search_public_catalogue(" ")
        with self.assertRaises(ValueError):
            search_public_catalogue("x")
