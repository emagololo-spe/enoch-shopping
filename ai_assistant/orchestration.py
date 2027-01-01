"""ETG AI request routing and typed, fail-closed tool broker.

The router selects a specialist profile only. The broker exposes no handlers
until a capability has a reviewed server-side adapter and contract tests.
Never accept actor identity, tenant scope, or approval state from request JSON.
"""
from dataclasses import dataclass

from .assistant_registry import get_assistant
from .governance import evaluate_tool_request


DIVISION_TO_ASSISTANT = {
    "general": "executive",
    "business_os": "executive",
    "marketplace": "customer_service",
    "finance": "finance",
    "ai": "software_engineering",
    "education": "education",
    "advertising": "marketing",
    "media": "media",
    "logistics": "logistics",
    "internet": "research",
    "hardware": "research",
    "trade": "research",
    "health_agri_energy": "research",
    "cybersecurity": "cybersecurity",
    "futurelab": "research",
}


@dataclass(frozen=True)
class RoutedAssistant:
    key: str
    name: str
    division: str
    enabled: bool


def route_conversation(conversation):
    """Resolve a conversation to a registered specialist without invoking AI."""
    key = DIVISION_TO_ASSISTANT.get(conversation.division, "executive")
    assistant = get_assistant(key)
    if assistant is None:
        # Fail closed if registry and router ever drift.
        raise LookupError("No registered assistant for this division.")
    return RoutedAssistant(
        key=assistant.key,
        name=assistant.name,
        division=conversation.division,
        enabled=False,
    )


# No production tool adapters are registered by this module. Do not populate
# this map with arbitrary callables or user-controlled names. Each future
# adapter requires a reviewed schema, server-side permission check and tests.
_TOOL_HANDLERS = {}


def invoke_allowlisted_tool(
    assistant_key,
    capability,
    payload,
    *,
    actor,
    tenant_match,
    assistant_enabled=False,
):
    """Evaluate and dispatch a typed capability; deny unless an adapter exists.

    This deliberately never trusts identity/tenant/approval fields from payload.
    """
    if not isinstance(payload, dict):
        return {"ok": False, "code": "invalid_payload", "result": None}
    decision = evaluate_tool_request(
        assistant_key,
        capability,
        assistant_enabled=assistant_enabled,
        actor_authenticated=bool(getattr(actor, "is_authenticated", False)),
        tenant_match=bool(tenant_match),
    )
    if not decision.allowed:
        return {"ok": False, "code": decision.code, "result": None}
    handler = _TOOL_HANDLERS.get(capability)
    if handler is None:
        return {"ok": False, "code": "no_reviewed_adapter", "result": None}
    # Adapters must be registered in code review, never by database/user input.
    return {"ok": True, "code": "executed", "result": handler(actor=actor, payload=payload)}
