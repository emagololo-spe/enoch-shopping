"""Owner-only, disabled-by-default ETG AI Control Centre."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .assistant_registry import list_assistants, is_control_owner


@login_required(login_url="/etg/login/")
@require_GET
@never_cache
def ai_control_centre(request):
    enabled = bool(getattr(settings, "ETG_AI_CONTROL_CENTRE_ENABLED", False))
    owner_id = getattr(settings, "ETG_AI_CONTROL_OWNER_USER_ID", 0)
    if not enabled or not is_control_owner(request.user, owner_id):
        raise PermissionDenied
    return render(request, "ai_assistant/control_centre.html", {
        "assistants": list_assistants(),
        "provider_configured": False,
        "activation_notice": "Assistant registry only. All specialist assistants remain disabled until provider, permissions, budgets, approvals and evaluations pass release review.",
    })
