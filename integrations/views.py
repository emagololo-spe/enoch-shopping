from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import IntegrationConnection, IntegrationProvider


@login_required
def directory(request):
    providers = IntegrationProvider.objects.filter(is_listed=True).prefetch_related("connection")
    return render(request, "integrations/directory.html", {"providers": providers})


@login_required
@staff_member_required
def management(request):
    connections = IntegrationConnection.objects.select_related("provider", "updated_by")
    return render(request, "integrations/management.html", {"connections": connections})


@login_required
@staff_member_required
@require_POST
def update_connection(request, connection_id):
    connection = get_object_or_404(IntegrationConnection.objects.select_related("provider"), pk=connection_id)
    requested_status = request.POST.get("status", "")
    allowed = {
        IntegrationConnection.Status.PLANNED,
        IntegrationConnection.Status.AVAILABLE,
        IntegrationConnection.Status.CREDENTIALS_PENDING,
        IntegrationConnection.Status.DISCONNECTED,
        IntegrationConnection.Status.ERROR,
    }
    if requested_status not in allowed:
        messages.error(request, "Connected status can only be set by a successful provider verification.")
        return redirect("integrations:management")
    connection.status = requested_status
    connection.credential_reference = request.POST.get("credential_reference", "").strip()[:120]
    connection.configuration_note = request.POST.get("configuration_note", "").strip()[:500]
    connection.updated_by = request.user
    connection.last_verified_at = None
    connection.save(update_fields=("status", "credential_reference", "configuration_note", "updated_by", "last_verified_at", "updated_at"))
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(IntegrationConnection).pk,
        object_id=str(connection.pk), object_repr=str(connection)[:200], action_flag=CHANGE,
        change_message=f"Integration configuration updated for {connection.provider.name}; status={connection.status}. Secret values are not stored.",
    )
    messages.success(request, f"{connection.provider.name} integration settings updated.")
    return redirect("integrations:management")
