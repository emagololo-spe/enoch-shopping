from django.contrib import messages as flash_messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import AIProviderConfig, Conversation, Message


@login_required
def workspace(request, conversation_id=None):
    conversations = Conversation.objects.filter(owner=request.user, is_archived=False)
    conversation = None
    if conversation_id is not None:
        conversation = get_object_or_404(conversations, pk=conversation_id)
    if request.method == "POST":
        action = request.POST.get("action", "send")
        if action == "new":
            division = request.POST.get("division", Conversation.Division.GENERAL)
            valid_divisions = {value for value, _label in Conversation.Division.choices}
            if division not in valid_divisions:
                division = Conversation.Division.GENERAL
            conversation = Conversation.objects.create(owner=request.user, division=division)
            return redirect("ai_assistant:conversation", conversation_id=conversation.pk)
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
                flash_messages.info(request, "Your message is saved. AI replies are unavailable because no provider adapter is configured yet.")
                return redirect("ai_assistant:conversation", conversation_id=conversation.pk)
    provider = AIProviderConfig.objects.order_by("-updated_at").first()
    return render(request, "ai_assistant/workspace.html", {
        "conversations": conversations,
        "conversation": conversation,
        "divisions": Conversation.Division.choices,
        "provider_available": False,
        "provider_status": provider.get_status_display() if provider else "Not configured",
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
    return JsonResponse({
        "id": conversation.pk,
        "division": conversation.division,
        "title": conversation.title,
        "messages": [{"role": item.role, "content": item.content, "created_at": item.created_at.isoformat()} for item in conversation.messages.all()],
        "ai_available": False,
        "notice": "No AI provider adapter is configured. Messages are stored privately; no generated reply is available.",
    })


@login_required
@user_passes_test(lambda user: user.is_staff)
def provider_settings(request):
    config = AIProviderConfig.objects.order_by("-updated_at").first()
    if request.method == "POST":
        name = request.POST.get("name", "").strip()[:80] or "ETG AI provider"
        model_name = request.POST.get("model_name", "").strip()[:120]
        api_base_url = request.POST.get("api_base_url", "").strip()
        credential_reference = request.POST.get("credential_reference", "").strip()[:120]
        if len(api_base_url) > 0 and not api_base_url.startswith("https://"):
            flash_messages.error(request, "Use an HTTPS provider endpoint.")
        else:
            if config is None:
                config = AIProviderConfig()
            config.name = name
            config.model_name = model_name
            config.api_base_url = api_base_url
            config.credential_reference = credential_reference
            config.status = AIProviderConfig.Status.CREDENTIALS_PENDING if credential_reference else AIProviderConfig.Status.NOT_CONFIGURED
            config.updated_by = request.user
            config.save()
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(AIProviderConfig).pk,
                object_id=str(config.pk), object_repr=str(config)[:200],
                action_flag=CHANGE, change_message="ETG AI provider configuration metadata updated; no secret value stored.",
            )
            flash_messages.success(request, "Provider metadata saved. This does not connect or activate an AI provider.")
            return redirect("ai_assistant:provider_settings")
    return render(request, "ai_assistant/provider_settings.html", {"config": config})


@login_required
@user_passes_test(lambda user: user.is_staff)
def provider_status_api(request):
    config = AIProviderConfig.objects.order_by("-updated_at").first()
    return JsonResponse({"configured": bool(config and config.credential_reference), "adapter_available": False, "status": config.get_status_display() if config else "Not configured"})
