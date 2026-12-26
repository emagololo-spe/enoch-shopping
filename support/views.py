from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import SupportTicketForm, TicketReplyForm
from .models import SupportTicket
from .customer_notifications import notify_ticket_customer, notify_ticket_assignee


def _ticket_queryset(user):
    qs = SupportTicket.objects.select_related("requester", "assigned_to").prefetch_related("replies__author")
    return qs if user.is_staff else qs.filter(requester=user)


@login_required
def ticket_list(request):
    tickets = _ticket_queryset(request.user)
    if request.user.is_staff and request.GET.get("queue") == "all":
        pass
    context = {"tickets": tickets, "is_support_staff": request.user.is_staff}
    return render(request, "support/ticket_list.html", context)


@login_required
def ticket_create(request):
    if request.method == "POST":
        form = SupportTicketForm(request.POST)
        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.requester = request.user
            ticket.save()
            notify_ticket_customer(ticket, event="created")
            messages.success(request, f"Support request {ticket.reference} was created.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
    else:
        form = SupportTicketForm()
    return render(request, "support/ticket_form.html", {"form": form})


@login_required
def ticket_detail(request, ticket_id):
    ticket = get_object_or_404(_ticket_queryset(request.user), pk=ticket_id)
    if request.method == "POST":
        form = TicketReplyForm(request.POST)
        if ticket.status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED) and not request.user.is_staff:
            messages.error(request, "This ticket is closed. Reopen it by creating a new support request.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
        if form.is_valid():
            reply = form.save(commit=False)
            reply.ticket = ticket
            reply.author = request.user
            with transaction.atomic():
                reply.save()
                if request.user.is_staff:
                    notify_ticket_customer(ticket, event="staff_reply")
                else:
                    notify_ticket_assignee(ticket)
                if request.user.is_staff:
                    if ticket.status == SupportTicket.Status.OPEN:
                        ticket.status = SupportTicket.Status.IN_PROGRESS
                    ticket.assigned_to = ticket.assigned_to or request.user
                else:
                    ticket.status = SupportTicket.Status.OPEN
                    ticket.resolved_at = None
                ticket.save(update_fields=("status", "assigned_to", "resolved_at", "updated_at"))
            messages.success(request, "Your reply was added.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
    else:
        form = TicketReplyForm()
    return render(request, "support/ticket_detail.html", {"ticket": ticket, "form": form})


@login_required
@user_passes_test(lambda user: user.is_staff)
@require_POST
def ticket_update_status(request, ticket_id):
    ticket = get_object_or_404(SupportTicket, pk=ticket_id)
    new_status = request.POST.get("status")
    valid = {value for value, _label in SupportTicket.Status.choices}
    if new_status not in valid:
        messages.error(request, "Choose a valid ticket status.")
        return redirect("support:ticket_detail", ticket_id=ticket.pk)
    old_status = ticket.status
    ticket.status = new_status
    ticket.assigned_to = ticket.assigned_to or request.user
    ticket.resolved_at = timezone.now() if new_status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED) else None
    ticket.save(update_fields=("status", "assigned_to", "resolved_at", "updated_at"))
    if old_status != new_status:
        notify_ticket_customer(ticket, event="status")
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(SupportTicket).pk,
        object_id=str(ticket.pk), object_repr=str(ticket)[:200], action_flag=CHANGE,
        change_message=f"Support ticket status changed from {old_status} to {new_status}.",
    )
    messages.success(request, f"Ticket status changed to {ticket.get_status_display()}.")
    return redirect("support:ticket_detail", ticket_id=ticket.pk)


@login_required
def customer_communication_centre(request):
    """Private customer hub combining support, privacy requests and notifications."""
    from notifications.models import Notification
    from users.models import CustomerDataRightsRequest

    user = request.user
    tickets = SupportTicket.objects.filter(requester=user)
    privacy_requests = CustomerDataRightsRequest.objects.filter(requester=user)
    context = {
        "ticket_count": tickets.count(),
        "privacy_count": privacy_requests.count(),
        "unread_count": Notification.objects.filter(user=user, is_read=False).count(),
        "recent_tickets": tickets.order_by("-updated_at")[:5],
        "recent_privacy_requests": privacy_requests.order_by("-received_at")[:5],
    }
    return render(request, "support/customer_communication_centre.html", context)
