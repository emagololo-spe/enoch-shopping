from types import SimpleNamespace

from django.test import SimpleTestCase

from .orchestration import invoke_allowlisted_tool, route_conversation


class ETGAIOrchestrationTests(SimpleTestCase):
    def test_divisions_route_to_registered_specialists_without_enabling_them(self):
        for division, expected in (
            ("finance", "finance"),
            ("marketplace", "customer_service"),
            ("cybersecurity", "cybersecurity"),
            ("media", "media"),
            ("futurelab", "research"),
        ):
            routed = route_conversation(SimpleNamespace(division=division))
            self.assertEqual(routed.key, expected)
            self.assertFalse(routed.enabled)

    def test_unknown_division_uses_restricted_executive_profile(self):
        routed = route_conversation(SimpleNamespace(division="unknown"))
        self.assertEqual(routed.key, "executive")
        self.assertFalse(routed.enabled)

    def test_broker_rejects_untrusted_payload_shape(self):
        result = invoke_allowlisted_tool(
            "executive", "approved_kpi_read", ["not", "an", "object"],
            actor=SimpleNamespace(is_authenticated=True), tenant_match=True,
            assistant_enabled=True,
        )
        self.assertEqual(result["code"], "invalid_payload")

    def test_broker_does_not_trust_payload_identity_or_dispatch_unregistered_tools(self):
        result = invoke_allowlisted_tool(
            "executive", "approved_kpi_read",
            {"actor_id": 999, "tenant_id": "other", "approval": True},
            actor=SimpleNamespace(is_authenticated=True), tenant_match=True,
            assistant_enabled=True,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "no_reviewed_adapter")

    def test_broker_denies_unauthenticated_actor(self):
        result = invoke_allowlisted_tool(
            "executive", "approved_kpi_read", {},
            actor=SimpleNamespace(is_authenticated=False), tenant_match=True,
            assistant_enabled=True,
        )
        self.assertEqual(result["code"], "authentication_required")
