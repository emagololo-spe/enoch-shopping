from django.test import SimpleTestCase

from .governance import evaluate_tool_request


class ETGAIToolGovernanceTests(SimpleTestCase):
    def test_unknown_assistant_is_denied(self):
        decision = evaluate_tool_request(
            "unknown", "approved_kpi_read",
            assistant_enabled=True, actor_authenticated=True, tenant_match=True,
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, "unknown_assistant")

    def test_authentication_and_tenant_scope_fail_closed(self):
        unauthenticated = evaluate_tool_request(
            "executive", "approved_kpi_read",
            assistant_enabled=True, actor_authenticated=False, tenant_match=True,
        )
        cross_tenant = evaluate_tool_request(
            "executive", "approved_kpi_read",
            assistant_enabled=True, actor_authenticated=True, tenant_match=False,
        )
        self.assertEqual(unauthenticated.code, "authentication_required")
        self.assertEqual(cross_tenant.code, "tenant_scope_mismatch")

    def test_assistant_is_disabled_by_default(self):
        decision = evaluate_tool_request(
            "executive", "approved_kpi_read",
            actor_authenticated=True, tenant_match=True,
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, "assistant_disabled")

    def test_unlisted_capability_is_denied(self):
        decision = evaluate_tool_request(
            "executive", "transfer_money",
            assistant_enabled=True, actor_authenticated=True, tenant_match=True,
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, "human_workflow_required")

    def test_human_approval_does_not_grant_direct_execution(self):
        decision = evaluate_tool_request(
            "executive", "approved_kpi_read",
            assistant_enabled=True, actor_authenticated=True,
            tenant_match=True, human_approval=True,
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, "approval_not_execution")

    def test_allowlisted_read_capability_can_be_evaluated(self):
        decision = evaluate_tool_request(
            "executive", "approved_kpi_read",
            assistant_enabled=True, actor_authenticated=True, tenant_match=True,
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.code, "allowlisted_read_or_draft")
