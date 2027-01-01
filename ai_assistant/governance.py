"""Fail-closed policy evaluation for future ETG AI tool requests.

This module does not execute tools. It provides a central policy decision that
must be called by a separately implemented tool broker before any integration.
"""
from dataclasses import dataclass

from .assistant_registry import get_assistant


# These operations are never directly executable by an assistant. A future
# human approval workflow may authorize a separate, narrowly scoped service
# operation; approval must not turn the assistant into the actor.
HIGH_IMPACT_ACTIONS = frozenset({
    "transfer_money",
    "release_payout",
    "approve_loan",
    "change_beneficiary",
    "refund",
    "change_access",
    "delete_account",
    "deploy",
    "production_data_change",
    "publish",
    "broadcast",
    "ad_spend",
    "hire",
    "fire",
    "discipline",
    "change_pay",
    "sign_contract",
    "commit_funds",
})

@dataclass(frozen=True)
class ToolDecision:
    allowed: bool
    code: str
    reason: str


def evaluate_tool_request(
    assistant_key,
    capability,
    *,
    assistant_enabled=False,
    actor_authenticated=False,
    tenant_match=False,
    human_approval=False,
):
    """Return a fail-closed decision; never invoke the requested capability."""
    assistant = get_assistant(assistant_key)
    if assistant is None:
        return ToolDecision(False, "unknown_assistant", "Assistant is not registered.")
    if not actor_authenticated:
        return ToolDecision(False, "authentication_required", "An authenticated human actor is required.")
    if not tenant_match:
        return ToolDecision(False, "tenant_scope_mismatch", "The request is outside the actor's authorised tenant scope.")
    if capability in HIGH_IMPACT_ACTIONS or capability in assistant.prohibited_actions:
        return ToolDecision(False, "human_workflow_required", "This action is prohibited for direct assistant execution and requires a separate human-controlled workflow.")
    if capability not in assistant.allowed_capabilities:
        return ToolDecision(False, "capability_not_allowlisted", "The capability is not allowlisted for this assistant.")
    if not assistant_enabled:
        return ToolDecision(False, "assistant_disabled", "This assistant is disabled.")
    # The registry currently describes only read/draft capabilities. Human
    # approval is intentionally not treated as sufficient to grant a tool.
    if human_approval:
        return ToolDecision(False, "approval_not_execution", "Approval does not grant the assistant direct execution authority.")
    return ToolDecision(True, "allowlisted_read_or_draft", "Capability is allowlisted for this authenticated actor and tenant.")
