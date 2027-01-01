from django.conf import settings
from django.contrib import messages as flash_messages
import json
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
import re
from urllib.parse import urlsplit

from .models import AI_DATA_CONSENT_VERSION, AIDataConsent, AIProviderConfig, AgentGatewayAuditEvent, Conversation, Message
from .services import AIProviderUnavailable, generate_reply, has_current_ai_data_consent, provider_readiness
from .agent_gateway import discover_capabilities, search_public_catalogue
from .assistant_registry import is_control_owner
from users.throttles import AgentGatewayRateThrottle


@login_required
def workspace(request, conversation_id=None):
    conversations = Conversation.objects.filter(owner=request.user, is_archived=False)
    conversation = get_object_or_404(conversations, pk=conversation_id) if conversation_id is not None else None
    if request.method == "POST":
        action = request.POST.get("action", "send")
        if action == "new":
            division = request.POST.get("division", Conversation.Division.GENERAL)
            valid_divisions = {value for value, _label in Conversation.Division.choices}
            if division not in valid_divisions:
                division = Conversation.Division.GENERAL
            conversation = Conversation.objects.create(owner=request.user, division=division)
            return redirect("ai_assistant:conversation", conversation_id=conversation.pk)
        if action == "grant_ai_consent":
            if request.POST.get("consent_confirmed") != "yes":
                flash_messages.error(request, "Please confirm the AI data-use notice before granting consent.")
            else:
                consent, _created = AIDataConsent.objects.get_or_create(
                    user=request.user,
                    defaults={
                        "consent_version": AI_DATA_CONSENT_VERSION,
                        "granted_at": timezone.now(),
                    },
                )
                consent.consent_version = AI_DATA_CONSENT_VERSION
                consent.granted_at = timezone.now()
                consent.revoked_at = None
                consent.save(update_fields=("consent_version", "granted_at", "revoked_at", "updated_at"))
                flash_messages.success(request, "External AI processing consent is enabled. You can revoke it at any time.")
            return redirect("ai_assistant:conversation", conversation_id=conversation.pk) if conversation else redirect("ai_assistant:workspace")
        if action == "revoke_ai_consent":
            AIDataConsent.objects.filter(user=request.user, revoked_at__isnull=True).update(
                revoked_at=timezone.now(),
                updated_at=timezone.now(),
            )
            flash_messages.success(request, "External AI processing consent has been revoked. New messages will not be sent to the AI provider.")
            return redirect("ai_assistant:conversation", conversation_id=conversation.pk) if conversation else redirect("ai_assistant:workspace")
        if action == "send" and conversation:
            content = request.POST.get("content", "").strip()
            if not content or len(content) > 8000:
                flash_messages.error(request, "Enter a message of 1–8,000 characters.")
            elif Message.objects.filter(conversation__owner=request.user, role=Message.Role.USER, created_at__gte=timezone.now()-timezone.timedelta(hours=1)).count() >= 30:
                flash_messages.error(request, "You have reached the current assistant message limit. Please try again later.")
            else:
                with transaction.atomic():
                    Message.objects.create(conversation=conversation, role=Message.Role.USER, content=content)
                    if conversation.title == "New conversation":
                        conversation.title = content[:117] + ("..." if len(content) > 117 else "")
                    conversation.save(update_fields=("title", "updated_at"))
                try:
                    answer = generate_reply(conversation)
                    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content=answer)
                    flash_messages.success(request, "ETG AI replied.")
                except AIProviderUnavailable as exc:
                    flash_messages.info(request, f"Your message is saved. AI reply unavailable: {exc}")
                return redirect("ai_assistant:conversation", conversation_id=conversation.pk)
    provider = AIProviderConfig.objects.order_by("-updated_at").first()
    ready, reason = provider_readiness(provider)
    return render(request, "ai_assistant/workspace.html", {
        "conversations": conversations, "conversation": conversation,
        "divisions": Conversation.Division.choices, "provider_available": ready,
        "provider_status": reason if not ready else "Provider configured and allowlisted.",
        "ai_consent_granted": has_current_ai_data_consent(request.user),
    })


@login_required
@require_POST
def archive_conversation(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user)
    conversation.is_archived = True
    conversation.save(update_fields=("is_archived", "updated_at"))
    flash_messages.success(request, "Conversation archived.")
    return redirect("ai_assistant:workspace")


@login_required
def conversation_api(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user)
    ready, reason = provider_readiness(AIProviderConfig.objects.order_by("-updated_at").first())
    return JsonResponse({
        "id": conversation.pk, "division": conversation.division, "title": conversation.title,
        "messages": [{"role": item.role, "content": item.content, "created_at": item.created_at.isoformat()} for item in conversation.messages.all()],
        "ai_available": ready, "notice": reason,
        "external_ai_consent": has_current_ai_data_consent(request.user),
    })


@login_required
@user_passes_test(lambda user: is_control_owner(user, getattr(settings, "ETG_AI_CONTROL_OWNER_USER_ID", 0)))
def provider_settings(request):
    config = AIProviderConfig.objects.order_by("-updated_at").first()
    if request.method == "POST":
        name = request.POST.get("name", "").strip()[:80] or "ETG AI provider"
        model_name = request.POST.get("model_name", "").strip()[:120]
        api_base_url = request.POST.get("api_base_url", "").strip()
        credential_reference = request.POST.get("credential_reference", "").strip()[:120]
        try:
            parsed = urlsplit(api_base_url) if api_base_url else None
            parsed_port = parsed.port if parsed else None
        except ValueError:
            parsed = None
            parsed_port = -1
        valid_url = not api_base_url or (
            parsed is not None
            and parsed.scheme == "https"
            and bool(parsed.hostname)
            and not parsed.username
            and not parsed.password
            and parsed_port in (None, 443)
        )
        valid_reference = not credential_reference or bool(re.fullmatch(r"ETG_AI_PROVIDER_[A-Z0-9_]{3,100}", credential_reference))
        if not valid_url:
            flash_messages.error(request, "Use a valid HTTPS endpoint on the standard HTTPS port.")
        elif not valid_reference:
            flash_messages.error(request, "Credential reference must use the dedicated ETG_AI_PROVIDER_ environment-variable prefix.")
        else:
            if config is None:
                config = AIProviderConfig()
            config.name, config.model_name = name, model_name
            config.api_base_url, config.credential_reference = api_base_url, credential_reference
            config.status = AIProviderConfig.Status.CREDENTIALS_PENDING if credential_reference else AIProviderConfig.Status.NOT_CONFIGURED
            config.updated_by = request.user
            config.save()
            LogEntry.objects.log_action(
                user_id=request.user.pk, content_type_id=ContentType.objects.get_for_model(AIProviderConfig).pk,
                object_id=str(config.pk), object_repr=str(config)[:200], action_flag=CHANGE,
                change_message="ETG AI provider configuration metadata updated; no secret value stored.",
            )
            flash_messages.success(request, "Provider metadata saved. Runtime readiness still requires an allowlisted host and environment credential.")
            return redirect("ai_assistant:provider_settings")
    ready, reason = provider_readiness(config)
    return render(request, "ai_assistant/provider_settings.html", {"config": config, "provider_ready": ready, "provider_reason": reason})


@login_required
@user_passes_test(lambda user: is_control_owner(user, getattr(settings, "ETG_AI_CONTROL_OWNER_USER_ID", 0)))
def provider_status_api(request):
    config = AIProviderConfig.objects.order_by("-updated_at").first()
    ready, reason = provider_readiness(config)
    return JsonResponse({"configured": bool(config and config.credential_reference), "adapter_available": ready, "status": reason})



def _agent_gateway_response(request, *, action, outcome, status, payload, result_count=0):
    """Persist minimal audit metadata and attach a correlation ID to the response."""
    from uuid import uuid4

    request_id = uuid4()
    AgentGatewayAuditEvent.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        request_id=request_id,
        action=str(action or "unknown")[:80],
        outcome=outcome,
        response_status=status,
        result_count=min(max(int(result_count), 0), 65535),
    )
    response = JsonResponse(payload, status=status)
    response["X-ETG-Request-ID"] = str(request_id)
    return response


@login_required
def agent_capabilities_api(request):
    """Expose the currently enabled, read-only agent capability catalogue."""
    throttle = AgentGatewayRateThrottle()
    if not throttle.allow_request(request, None):
        return _agent_gateway_response(
            request, action="request.throttled", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=429, payload={"error": "AI agent request limit reached. Please try again later."},
        )
    if request.method != "GET":
        return _agent_gateway_response(
            request, action="capabilities.discover", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=405, payload={"error": "Use GET to discover capabilities."},
        )
    return _agent_gateway_response(
        request, action="capabilities.discover", outcome=AgentGatewayAuditEvent.Outcome.SUCCESS,
        status=200, payload={
            "gateway_version": "2026-12-30-v1",
            "mode": "read_only",
            "capabilities": discover_capabilities(),
            "safety": {
                "can_create_orders": False,
                "can_charge_or_transfer_money": False,
                "can_change_accounts_or_payout_destinations": False,
                "can_approve_refunds_or_staff_decisions": False,
            },
        },
    )


@login_required
@require_POST
def agent_invoke_api(request):
    """Invoke one explicitly allowlisted, read-only public catalogue capability."""
    throttle = AgentGatewayRateThrottle()
    if not throttle.allow_request(request, None):
        return _agent_gateway_response(
            request, action="request.throttled", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=429, payload={"error": "AI agent request limit reached. Please try again later."},
        )
    if len(request.body) > 4096:
        return _agent_gateway_response(
            request, action="request.validate", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=413, payload={"error": "Request body is too large."},
        )
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _agent_gateway_response(
            request, action="request.validate", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=400, payload={"error": "Request body must be valid JSON."},
        )
    if not isinstance(payload, dict):
        return _agent_gateway_response(
            request, action="request.validate", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=400, payload={"error": "Request body must be a JSON object."},
        )
    if set(payload) != {"action", "query"} or not isinstance(payload.get("query"), str):
        return _agent_gateway_response(
            request, action="request.validate", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=400, payload={"error": "Only action and text query fields are accepted."},
        )

    action = payload.get("action")
    if action != "marketplace.catalogue.search":
        return _agent_gateway_response(
            request, action="capability.denied", outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=403, payload={"error": "This capability is not enabled."},
        )

    try:
        results = search_public_catalogue(payload["query"])
    except (TypeError, ValueError):
        return _agent_gateway_response(
            request, action=action, outcome=AgentGatewayAuditEvent.Outcome.REJECTED,
            status=400, payload={"error": "Search query must contain 2–120 characters."},
        )

    return _agent_gateway_response(
        request, action=action, outcome=AgentGatewayAuditEvent.Outcome.SUCCESS,
        status=200, result_count=len(results), payload={
            "action": action,
            "read_only": True,
            "results": results,
            "count": len(results),
            "notice": "Results are public catalogue information, not a stock reservation or delivery guarantee.",
        },
    )
