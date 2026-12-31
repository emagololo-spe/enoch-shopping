from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import SupportTicketForm, TicketReplyForm
from .models import SupportTicket, TicketReply
from .sla import ticket_response_sla, privacy_review_overdue
from .customer_notifications import notify_ticket_customer, notify_ticket_assignee
from users.access_control import has_division_access


def _has_customer_care_access(user, minimum_role="staff"):
    return has_division_access(user, "customer-care", minimum_role)

def _customer_care_staff_queryset(minimum_role="staff"):
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    from users.access_control import division_group_name, GLOBAL_ADMIN_GROUP

    roles = ("staff", "supervisor", "owner") if minimum_role == "staff" else ("supervisor", "owner")
    group_names = [division_group_name("customer-care", role) for role in roles]
    User = get_user_model()
    return User.objects.filter(is_staff=True, is_active=True).filter(
        Q(is_superuser=True) | Q(groups__name=GLOBAL_ADMIN_GROUP) | Q(groups__name__in=group_names)
    ).distinct()


def _ticket_queryset(user):
    qs = SupportTicket.objects.select_related("requester", "assigned_to").prefetch_related("replies__author")
    return qs if _has_customer_care_access(user, "viewer") else qs.filter(requester=user)


@login_required
def ticket_list(request):
    tickets = _ticket_queryset(request.user)
    if _has_customer_care_access(request.user, "viewer") and request.GET.get("queue") == "all":
        pass
    context = {"tickets": tickets, "is_support_staff": _has_customer_care_access(request.user, "staff")}
    return render(request, "support/ticket_list.html", context)


@login_required
def ticket_create(request):
    if request.method == "POST":
        form = SupportTicketForm(request.POST, user=request.user)
        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.requester = request.user
            with transaction.atomic():
                ticket.save()
                TicketReply.objects.create(
                    ticket=ticket, author=request.user,
                    body=form.cleaned_data["description"],
                )
            notify_ticket_customer(ticket, event="created")
            messages.success(request, f"Support request {ticket.reference} was created.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
    else:
        form = SupportTicketForm(user=request.user)
    return render(request, "support/ticket_form.html", {"form": form})


@login_required
def ticket_detail(request, ticket_id):
    ticket = get_object_or_404(_ticket_queryset(request.user), pk=ticket_id)
    if request.method == "POST":
        if _has_customer_care_access(request.user, "viewer") and not _has_customer_care_access(request.user, "staff"):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        form = TicketReplyForm(request.POST)
        if ticket.status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED) and not _has_customer_care_access(request.user, "staff"):
            messages.error(request, "This ticket is closed. Reopen it by creating a new support request.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
        if form.is_valid():
            with transaction.atomic():
                # Re-read and lock the ticket before checking its state or appending
                # a reply, so a concurrent close/reply cannot be overwritten.
                ticket = get_object_or_404(
                    _ticket_queryset(request.user).select_for_update(), pk=ticket_id
                )
                if ticket.status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED) and not _has_customer_care_access(request.user, "staff"):
                    messages.error(request, "This ticket is closed. Reopen it by creating a new support request.")
                    return redirect("support:ticket_detail", ticket_id=ticket.pk)
                reply = form.save(commit=False)
                reply.ticket = ticket
                reply.author = request.user
                reply.save()
                if _has_customer_care_access(request.user, "staff"):
                    if ticket.status == SupportTicket.Status.OPEN:
                        ticket.status = SupportTicket.Status.IN_PROGRESS
                    ticket.assigned_to = ticket.assigned_to or request.user
                    notify_ticket_customer(ticket, event="staff_reply")
                else:
                    ticket.status = SupportTicket.Status.OPEN
                    ticket.resolved_at = None
                    notify_ticket_assignee(ticket)
                ticket.save(update_fields=("status", "assigned_to", "resolved_at", "updated_at"))
            messages.success(request, "Your reply was added.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
    else:
        form = TicketReplyForm()
    return render(request, "support/ticket_detail.html", {"ticket": ticket, "form": form})


@login_required
@require_POST
def ticket_update_status(request, ticket_id):
    from django.core.exceptions import PermissionDenied
    if not _has_customer_care_access(request.user, "staff"):
        raise PermissionDenied
    submitted_statuses = request.POST.getlist("status")
    new_status = submitted_statuses[0] if len(submitted_statuses) == 1 else None
    valid = {value for value, _label in SupportTicket.Status.choices}
    if not isinstance(new_status, str) or new_status not in valid:
        messages.error(request, "Choose one valid ticket status.")
        from django.http import HttpResponseBadRequest
        return HttpResponseBadRequest("Choose one valid ticket status.")
    allowed_transitions = {
        SupportTicket.Status.OPEN: {
            SupportTicket.Status.IN_PROGRESS, SupportTicket.Status.WAITING_CUSTOMER,
            SupportTicket.Status.RESOLVED,
        },
        SupportTicket.Status.IN_PROGRESS: {
            SupportTicket.Status.OPEN, SupportTicket.Status.WAITING_CUSTOMER,
            SupportTicket.Status.RESOLVED,
        },
        SupportTicket.Status.WAITING_CUSTOMER: {
            SupportTicket.Status.OPEN, SupportTicket.Status.IN_PROGRESS,
            SupportTicket.Status.RESOLVED,
        },
        SupportTicket.Status.RESOLVED: {SupportTicket.Status.CLOSED},
        SupportTicket.Status.CLOSED: set(),
    }
    with transaction.atomic():
        ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=ticket_id)
        old_status = ticket.status
        if new_status != old_status and new_status not in allowed_transitions.get(old_status, set()):
            messages.error(request, "That ticket status transition is not allowed. Ask a supervisor if the case needs reopening.")
            return redirect("support:ticket_detail", ticket_id=ticket.pk)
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
    from orders.models import RefundRequest, RefundDispute
    from django.db.models import Prefetch
    from shipping.models import Shipment, ShipmentEvent, ReturnRequest

    user = request.user
    tickets = SupportTicket.objects.filter(requester=user)
    privacy_requests = CustomerDataRightsRequest.objects.filter(requester=user)
    refunds = RefundRequest.objects.filter(customer=user).select_related("order_item__order")
    disputes = RefundDispute.objects.filter(customer=user).select_related("refund_request__order_item__order")
    shipments = Shipment.objects.filter(order__user=user).select_related("order").prefetch_related(
        Prefetch(
            "events",
            queryset=ShipmentEvent.objects.only(
                "id", "shipment_id", "event_type", "timestamp"
            ).order_by("-timestamp", "-pk"),
        )
    )
    returns = ReturnRequest.objects.filter(user=user, order__user=user).select_related("order")
    context = {
        "ticket_count": tickets.count(),
        "privacy_count": privacy_requests.count(),
        "refund_count": refunds.count(),
        "dispute_count": disputes.count(),
        "shipment_count": shipments.count(),
        "return_count": returns.count(),
        "unread_count": Notification.objects.filter(user=user, is_read=False).count(),
        "recent_tickets": tickets.order_by("-updated_at")[:5],
        "recent_privacy_requests": privacy_requests.order_by("-received_at")[:5],
        "recent_refunds": refunds.order_by("-created_at")[:5],
        "recent_disputes": disputes.order_by("-created_at")[:5],
        "recent_shipments": shipments.order_by("-updated_at")[:5],
        "recent_returns": returns.order_by("-updated_at")[:5],
    }
    return render(request, "support/customer_communication_centre.html", context)


@login_required
def staff_customer_care_dashboard(request):
    """Unified staff queue for support and privacy work; seven-day age is operational only."""
    from datetime import timedelta
    from django.core.exceptions import PermissionDenied
    from users.models import CustomerDataRightsRequest

    if not _has_customer_care_access(request.user, "staff"):
        raise PermissionDenied
    now = timezone.now()
    cutoff = now - timedelta(days=7)
    active_ticket_statuses = (
        SupportTicket.Status.OPEN,
        SupportTicket.Status.IN_PROGRESS,
        SupportTicket.Status.WAITING_CUSTOMER,
    )
    active_privacy_statuses = (
        CustomerDataRightsRequest.Status.RECEIVED,
        CustomerDataRightsRequest.Status.REVIEWING,
        CustomerDataRightsRequest.Status.NEEDS_INFORMATION,
        CustomerDataRightsRequest.Status.APPROVED,
    )
    tickets = SupportTicket.objects.select_related("requester", "assigned_to")
    privacy = CustomerDataRightsRequest.objects.select_related("requester", "assigned_to")

    metrics = {
        "open_tickets": tickets.filter(status__in=active_ticket_statuses).count(),
        "unassigned_tickets": tickets.filter(status__in=active_ticket_statuses, assigned_to__isnull=True).count(),
        "ageing_tickets": tickets.filter(status__in=active_ticket_statuses, created_at__lt=cutoff).count(),
        "overdue_sla_tickets": sum(1 for row in tickets.filter(status__in=active_ticket_statuses).only("created_at", "priority", "status", "requester_id", "assigned_to_id") if ticket_response_sla(row, now)["overdue"]),
        "active_privacy": privacy.filter(status__in=active_privacy_statuses).count(),
        "unassigned_privacy": privacy.filter(status__in=active_privacy_statuses, assigned_to__isnull=True).count(),
        "ageing_privacy": privacy.filter(status__in=active_privacy_statuses, received_at__lt=cutoff).count(),
        "overdue_privacy_review": sum(1 for row in privacy.filter(status__in=active_privacy_statuses).only("received_at", "status", "requester_id", "assigned_to_id") if privacy_review_overdue(row, now)["overdue"]),
        "my_active_tickets": tickets.filter(status__in=active_ticket_statuses, assigned_to=request.user).count(),
        "my_active_privacy": privacy.filter(status__in=active_privacy_statuses, assigned_to=request.user).count(),
    }

    kind = request.GET.get("kind", "")
    assignment = request.GET.get("assignment", "")
    age = request.GET.get("age", "")
    status = request.GET.get("status", "")
    if kind not in {"", "ticket", "privacy"}:
        kind = ""
    if assignment not in {"", "unassigned", "assigned", "mine"}:
        assignment = ""
    if age not in {"", "ageing", "recent"}:
        age = ""
    queue = []
    if kind in {"", "ticket"}:
        ticket_rows = tickets
        valid = {value for value, _label in SupportTicket.Status.choices}
        if status in valid:
            ticket_rows = ticket_rows.filter(status=status)
        if assignment == "unassigned":
            ticket_rows = ticket_rows.filter(assigned_to__isnull=True)
        elif assignment == "assigned":
            ticket_rows = ticket_rows.filter(assigned_to__isnull=False)
        elif assignment == "mine":
            ticket_rows = ticket_rows.filter(assigned_to=request.user)
        if age == "ageing":
            ticket_rows = ticket_rows.filter(created_at__lt=cutoff)
        elif age == "recent":
            ticket_rows = ticket_rows.filter(created_at__gte=cutoff)
        for item in ticket_rows.order_by("created_at")[:200]:
            item.queue_kind = "ticket"
            item.queue_date = item.created_at
            item.age_days = max(0, (now - item.created_at).days)
            item.response_sla = ticket_response_sla(item, now)
            queue.append(item)
    if kind in {"", "privacy"}:
        privacy_rows = privacy
        valid = {value for value, _label in CustomerDataRightsRequest.Status.choices}
        if status in valid:
            privacy_rows = privacy_rows.filter(status=status)
        if assignment == "unassigned":
            privacy_rows = privacy_rows.filter(assigned_to__isnull=True)
        elif assignment == "assigned":
            privacy_rows = privacy_rows.filter(assigned_to__isnull=False)
        elif assignment == "mine":
            privacy_rows = privacy_rows.filter(assigned_to=request.user)
        if age == "ageing":
            privacy_rows = privacy_rows.filter(received_at__lt=cutoff)
        elif age == "recent":
            privacy_rows = privacy_rows.filter(received_at__gte=cutoff)
        for item in privacy_rows.order_by("received_at")[:200]:
            item.queue_kind = "privacy"
            item.queue_date = item.received_at
            item.age_days = max(0, (now - item.received_at).days)
            item.review_sla = privacy_review_overdue(item, now)
            queue.append(item)
    queue.sort(key=lambda item: item.queue_date)
    status_choices = list(SupportTicket.Status.choices) + [
        choice for choice in CustomerDataRightsRequest.Status.choices
        if choice[0] not in {value for value, _label in SupportTicket.Status.choices}
    ]
    # Aggregate operational performance only; never retrieve or display reply bodies,
    # customer descriptions, privacy notes or event notes in this report.
    from django.db.models import Count, Min, Q
    from users.models import CustomerDataRightsEvent, CustomerDataRightsRequest
    from django.contrib.auth import get_user_model
    from .models import TicketReply

    period_value = request.GET.get("period", "30")
    if period_value not in {"7", "30", "90"}:
        period_value = "30"
    period_days = int(period_value)
    period_start = now - timedelta(days=period_days)

    period_tickets = SupportTicket.objects.filter(created_at__gte=period_start).annotate(
        first_staff_reply_at=Min("replies__created_at", filter=Q(replies__author__is_staff=True))
    )
    ticket_count = period_tickets.count()
    response_seconds = []
    for item in period_tickets.only("created_at", "resolved_at", "id"):
        if item.first_staff_reply_at:
            response_seconds.append(max(0, (item.first_staff_reply_at - item.created_at).total_seconds()))
    resolved_tickets = period_tickets.filter(
        status__in=(SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED),
        resolved_at__isnull=False,
    )
    resolution_seconds = [
        max(0, (item.resolved_at - item.created_at).total_seconds())
        for item in resolved_tickets.only("created_at", "resolved_at")
    ]
    privacy_period = CustomerDataRightsRequest.objects.filter(received_at__gte=period_start)
    completed_privacy = privacy_period.filter(
        status=CustomerDataRightsRequest.Status.COMPLETED, closed_at__isnull=False
    )
    privacy_completion_seconds = [
        max(0, (item.closed_at - item.received_at).total_seconds())
        for item in completed_privacy.only("received_at", "closed_at")
    ]

    reply_counts = {
        row["author_id"]: row["reply_count"]
        for row in TicketReply.objects.filter(
            created_at__gte=period_start, author__is_staff=True
        ).values("author_id").annotate(reply_count=Count("pk"))
    }
    assignment_counts = {
        row["assigned_to_id"]: row["total"]
        for row in SupportTicket.objects.filter(
            created_at__gte=period_start, assigned_to__is_staff=True
        ).values("assigned_to_id").annotate(total=Count("pk"))
    }
    privacy_action_counts = {
        row["actor_id"]: row["total"]
        for row in CustomerDataRightsEvent.objects.filter(
            occurred_at__gte=period_start, actor__is_staff=True
        ).values("actor_id").annotate(total=Count("pk"))
    }
    User = get_user_model()
    team_performance = []
    for member in _customer_care_staff_queryset("staff").only("id", "username").order_by("username"):
        assigned_count = assignment_counts.get(member.pk, 0)
        reply_count = reply_counts.get(member.pk, 0)
        privacy_action_count = privacy_action_counts.get(member.pk, 0)
        if assigned_count or reply_count or privacy_action_count:
            team_performance.append({
                "username": member.username,
                "assigned_tickets": assigned_count,
                "staff_replies": reply_count,
                "privacy_actions": privacy_action_count,
            })
    team_performance.sort(
        key=lambda row: (row["staff_replies"] + row["privacy_actions"], row["assigned_tickets"]),
        reverse=True,
    )
    performance = {
        "period_days": period_days,
        "tickets_created": ticket_count,
        "tickets_with_staff_response": len(response_seconds),
        "first_response_hours": round(sum(response_seconds) / len(response_seconds) / 3600, 1) if response_seconds else None,
        "tickets_resolved": len(resolution_seconds),
        "resolution_hours": round(sum(resolution_seconds) / len(resolution_seconds) / 3600, 1) if resolution_seconds else None,
        "privacy_received": privacy_period.count(),
        "privacy_completed": len(privacy_completion_seconds),
        "privacy_completion_hours": round(sum(privacy_completion_seconds) / len(privacy_completion_seconds) / 3600, 1) if privacy_completion_seconds else None,
    }
    return render(request, "support/staff_customer_care_dashboard.html", {
        "queue": queue[:300], "metrics": metrics, "performance": performance,
        "team_performance": team_performance, "period": period_value,
        "kind": kind, "assignment": assignment, "age": age, "status": status,
        "status_choices": status_choices,
        "privacy_admin_url": "/admin/users/customerdatarightsrequest/",
        "staff_supervisors": _customer_care_staff_queryset("supervisor").only("id", "username").order_by("username"),
    })


@login_required
@require_POST
def staff_assign_ticket_to_me(request, ticket_id):
    from django.core.exceptions import PermissionDenied
    if not _has_customer_care_access(request.user, "staff"):
        raise PermissionDenied
    with transaction.atomic():
        ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=ticket_id)
        active_statuses = {
            SupportTicket.Status.OPEN, SupportTicket.Status.IN_PROGRESS,
            SupportTicket.Status.WAITING_CUSTOMER,
        }
        if ticket.status not in active_statuses:
            messages.error(request, "Only active support tickets can be self-assigned.")
            return redirect("support:staff_customer_care")
        if ticket.assigned_to_id not in (None, request.user.pk):
            messages.error(request, "This ticket is already assigned. Ask a supervisor to reassign it.")
            return redirect("support:staff_customer_care")
        previous_assignee = ticket.assigned_to_id
        if previous_assignee != request.user.pk:
            ticket.assigned_to = request.user
            ticket.save(update_fields=("assigned_to", "updated_at"))
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(SupportTicket).pk,
                object_id=str(ticket.pk), object_repr=str(ticket)[:200], action_flag=CHANGE,
                change_message=f"Assigned support ticket to staff user {request.user.pk}; previous assignee id: {previous_assignee or 'none'}.",
            )
    messages.success(request, f"{ticket.reference} is assigned to you.")
    return redirect("support:staff_customer_care")


@login_required
@require_POST
def staff_assign_privacy_request_to_me(request, request_id):
    from django.core.exceptions import PermissionDenied
    from users.models import CustomerDataRightsRequest, CustomerDataRightsEvent
    if not _has_customer_care_access(request.user, "staff"):
        raise PermissionDenied
    with transaction.atomic():
        item = get_object_or_404(CustomerDataRightsRequest.objects.select_for_update(), pk=request_id)
        previous_assignee = item.assigned_to_id
        if previous_assignee != request.user.pk:
            item.assigned_to = request.user
            item.save(update_fields=("assigned_to", "updated_at"))
            CustomerDataRightsEvent.objects.create(
                request=item, actor=request.user, previous_status=item.status,
                new_status=item.status,
                note=f"Assignment changed by authorised staff; previous assignee id: {previous_assignee or 'none'}, new assignee id: {request.user.pk}.",
            )
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(CustomerDataRightsRequest).pk,
                object_id=str(item.pk), object_repr=str(item)[:200],
                action_flag=CHANGE,
                change_message=f"Assigned privacy request to staff user {request.user.pk}; previous assignee id: {previous_assignee or 'none'}.",
            )
    messages.success(request, f"Privacy request #{item.pk} is assigned to you.")
    return redirect("support:staff_customer_care")

@login_required
@require_POST
def staff_escalate_ticket(request, ticket_id):
    """Escalate an overdue active ticket and retain an admin audit entry."""
    from django.core.exceptions import PermissionDenied
    if not _has_customer_care_access(request.user, "staff"):
        raise PermissionDenied
    ticket = get_object_or_404(SupportTicket, pk=ticket_id)
    if ticket.status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED):
        messages.error(request, "A resolved or closed ticket cannot be escalated.")
        return redirect("support:staff_customer_care")
    if not ticket_response_sla(ticket)["overdue"]:
        messages.error(request, "This ticket has not passed its configured response target.")
        return redirect("support:staff_customer_care")
    previous_priority = ticket.priority
    if ticket.priority != SupportTicket.Priority.URGENT:
        ticket.priority = SupportTicket.Priority.URGENT
        ticket.save(update_fields=("priority", "updated_at"))
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(SupportTicket).pk,
        object_id=str(ticket.pk), object_repr=str(ticket)[:200], action_flag=CHANGE,
        change_message=f"Escalated overdue support ticket for supervisor review; priority changed from {previous_priority} to {ticket.priority}.",
    )
    messages.success(request, f"{ticket.reference} was escalated for supervisor review.")
    return redirect("support:staff_customer_care")


@login_required
@require_POST
def staff_escalate_privacy_request(request, request_id):
    """Assign an overdue privacy case to a selected staff supervisor and audit it."""
    from django.core.exceptions import PermissionDenied
    from django.contrib.auth import get_user_model
    from users.models import CustomerDataRightsRequest, CustomerDataRightsEvent
    from notifications.models import Notification
    if not _has_customer_care_access(request.user, "supervisor"):
        raise PermissionDenied
    User = get_user_model()
    supervisor = get_object_or_404(User, pk=request.POST.get("supervisor_id"), is_staff=True, is_active=True)
    if not _has_customer_care_access(supervisor, "supervisor"):
        raise PermissionDenied
    with transaction.atomic():
        item = get_object_or_404(CustomerDataRightsRequest.objects.select_for_update(), pk=request_id)
        if item.status not in {"received", "reviewing", "needs_information", "approved"}:
            messages.error(request, "Only active privacy requests can be escalated.")
            return redirect("support:staff_customer_care")
        if not privacy_review_overdue(item)["overdue"]:
            messages.error(request, "This privacy request has not passed its operational review target.")
            return redirect("support:staff_customer_care")
        previous_assignee = item.assigned_to_id
        item.assigned_to = supervisor
        item.save(update_fields=("assigned_to", "updated_at"))
        CustomerDataRightsEvent.objects.create(
            request=item, actor=request.user, previous_status=item.status,
            new_status=item.status,
            note=f"Overdue case escalated for supervisor review; previous assignee id: {previous_assignee or 'none'}, supervisor id: {supervisor.pk}.",
        )
        LogEntry.objects.log_action(
            user_id=request.user.pk,
            content_type_id=ContentType.objects.get_for_model(CustomerDataRightsRequest).pk,
            object_id=str(item.pk), object_repr=str(item)[:200], action_flag=CHANGE,
            change_message=f"Escalated overdue privacy request to supervisor user {supervisor.pk}.",
        )
        Notification.objects.create(
            user=supervisor, title="Privacy request escalated",
            message=f"Privacy request #{item.pk} requires supervisor review. Open the staff Customer Care dashboard.",
            kind="privacy_escalation", notification_type="account",
            related_id=item.pk, related_type="privacy_request",
        )
    messages.success(request, f"Privacy request #{item.pk} was escalated to {supervisor.username}.")
    return redirect("support:staff_customer_care")


@login_required
def staff_supervisor_control_centre(request):
    """Staff-only workload and escalation overview; never exposes case descriptions."""
    from django.contrib.auth import get_user_model
    from django.contrib.admin.models import LogEntry
    from django.contrib.contenttypes.models import ContentType
    from django.core.exceptions import PermissionDenied
    from django.db.models import Count, Q
    from users.models import CustomerDataRightsRequest

    if not _has_customer_care_access(request.user, "supervisor"):
        raise PermissionDenied

    User = get_user_model()
    active_ticket_statuses = (
        SupportTicket.Status.OPEN,
        SupportTicket.Status.IN_PROGRESS,
        SupportTicket.Status.WAITING_CUSTOMER,
    )
    active_privacy_statuses = (
        CustomerDataRightsRequest.Status.RECEIVED,
        CustomerDataRightsRequest.Status.REVIEWING,
        CustomerDataRightsRequest.Status.NEEDS_INFORMATION,
        CustomerDataRightsRequest.Status.APPROVED,
    )
    now = timezone.now()
    staff = list(_customer_care_staff_queryset("staff").order_by("username"))
    ticket_counts = {
        row["assigned_to_id"]: row["total"]
        for row in SupportTicket.objects.filter(status__in=active_ticket_statuses, assigned_to__isnull=False)
        .values("assigned_to_id").annotate(total=Count("pk"))
    }
    privacy_counts = {
        row["assigned_to_id"]: row["total"]
        for row in CustomerDataRightsRequest.objects.filter(status__in=active_privacy_statuses, assigned_to__isnull=False)
        .values("assigned_to_id").annotate(total=Count("pk"))
    }
    workload = [{
        "staff": member,
        "tickets": ticket_counts.get(member.pk, 0),
        "privacy": privacy_counts.get(member.pk, 0),
        "total": ticket_counts.get(member.pk, 0) + privacy_counts.get(member.pk, 0),
    } for member in staff]
    workload.sort(key=lambda row: (row["total"], row["staff"].username.lower()))

    active_tickets = SupportTicket.objects.filter(status__in=active_ticket_statuses)
    active_privacy = CustomerDataRightsRequest.objects.filter(status__in=active_privacy_statuses)
    overdue_ticket_ids = [
        item.pk for item in active_tickets.only("pk", "created_at", "priority", "status")
        if ticket_response_sla(item, now)["overdue"]
    ]
    overdue_privacy_ids = [
        item.pk for item in active_privacy.only("pk", "received_at", "status")
        if privacy_review_overdue(item, now)["overdue"]
    ]

    active_ticket_queue = active_tickets.select_related("requester", "assigned_to").order_by("created_at")[:50]
    unassigned_privacy = active_privacy.filter(assigned_to__isnull=True).select_related("requester").order_by("received_at")[:50]

    ticket_type = ContentType.objects.get_for_model(SupportTicket)
    privacy_type = ContentType.objects.get_for_model(CustomerDataRightsRequest)
    escalation_history = list(
        LogEntry.objects.filter(
            content_type__in=(ticket_type, privacy_type),
            change_message__icontains="Escalated",
        ).select_related("user", "content_type").order_by("-action_time")[:20]
    )
    return render(request, "support/staff_supervisor_control_centre.html", {
        "workload": workload,
        "staff_supervisors": staff,
        "unassigned_tickets": active_ticket_queue,
        "unassigned_privacy": unassigned_privacy,
        "escalation_history": escalation_history,
        "metrics": {
            "active_tickets": active_tickets.count(),
            "active_privacy": active_privacy.count(),
            "unassigned_tickets": active_tickets.filter(assigned_to__isnull=True).count(),
            "unassigned_privacy": active_privacy.filter(assigned_to__isnull=True).count(),
            "overdue_tickets": len(overdue_ticket_ids),
            "overdue_privacy": len(overdue_privacy_ids),
        },
        "overdue_ticket_ids": set(overdue_ticket_ids),
        "overdue_privacy_ids": set(overdue_privacy_ids),
        "division_scope_note": "Current support and privacy records do not carry a division field. This view therefore reports the shared Customer Care workload only; division-level attribution is not yet available.",
    })


@login_required
@require_POST
def staff_supervisor_reassign_ticket(request, ticket_id):
    """Reassign an active ticket to an active staff member with an admin audit."""
    from django.contrib.auth import get_user_model
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from notifications.models import Notification

    if not _has_customer_care_access(request.user, "supervisor"):
        raise PermissionDenied
    User = get_user_model()
    assignee = get_object_or_404(User, pk=request.POST.get("assignee_id"), is_staff=True, is_active=True)
    if not _has_customer_care_access(assignee, "staff"):
        from django.http import Http404
        raise Http404
    active = (SupportTicket.Status.OPEN, SupportTicket.Status.IN_PROGRESS, SupportTicket.Status.WAITING_CUSTOMER)
    with transaction.atomic():
        ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=ticket_id)
        if ticket.status not in active:
            messages.error(request, "Only active support tickets can be reassigned.")
            return redirect("support:staff_supervisor_control_centre")
        previous = ticket.assigned_to_id
        if previous != assignee.pk:
            ticket.assigned_to = assignee
            ticket.save(update_fields=("assigned_to", "updated_at"))
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(SupportTicket).pk,
                object_id=str(ticket.pk), object_repr=str(ticket)[:200],
                action_flag=CHANGE,
                change_message=f"Supervisor reassigned support ticket; previous assignee id: {previous or 'none'}, new assignee id: {assignee.pk}.",
            )
            Notification.objects.create(
                user=assignee, title="Support ticket assigned",
                message=f"{ticket.reference} has been assigned to you. Open the staff Customer Care dashboard.",
                kind="support_assignment", notification_type="account",
                related_id=ticket.pk, related_type="support_ticket",
            )
    messages.success(request, f"{ticket.reference} was assigned to {assignee.username}.")
    return redirect("support:staff_supervisor_control_centre")


@login_required
@require_POST
def staff_supervisor_reassign_privacy(request, request_id):
    """Reassign an active privacy request with append-only and admin audit history."""
    from django.contrib.auth import get_user_model
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from notifications.models import Notification
    from users.models import CustomerDataRightsRequest, CustomerDataRightsEvent

    if not _has_customer_care_access(request.user, "supervisor"):
        raise PermissionDenied
    User = get_user_model()
    assignee = get_object_or_404(User, pk=request.POST.get("assignee_id"), is_staff=True, is_active=True)
    if not _has_customer_care_access(assignee, "staff"):
        from django.http import Http404
        raise Http404
    active = {
        CustomerDataRightsRequest.Status.RECEIVED,
        CustomerDataRightsRequest.Status.REVIEWING,
        CustomerDataRightsRequest.Status.NEEDS_INFORMATION,
        CustomerDataRightsRequest.Status.APPROVED,
    }
    with transaction.atomic():
        item = get_object_or_404(CustomerDataRightsRequest.objects.select_for_update(), pk=request_id)
        if item.status not in active:
            messages.error(request, "Only active privacy requests can be reassigned.")
            return redirect("support:staff_supervisor_control_centre")
        previous = item.assigned_to_id
        if previous != assignee.pk:
            item.assigned_to = assignee
            item.save(update_fields=("assigned_to", "updated_at"))
            CustomerDataRightsEvent.objects.create(
                request=item, actor=request.user, previous_status=item.status,
                new_status=item.status,
                note=f"Supervisor reassignment; previous assignee id: {previous or 'none'}, new assignee id: {assignee.pk}.",
            )
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(CustomerDataRightsRequest).pk,
                object_id=str(item.pk), object_repr=str(item)[:200],
                action_flag=CHANGE,
                change_message=f"Supervisor reassigned privacy request; previous assignee id: {previous or 'none'}, new assignee id: {assignee.pk}.",
            )
            Notification.objects.create(
                user=assignee, title="Privacy request assigned",
                message=f"Privacy request #{item.pk} has been assigned to you. Open the staff Customer Care dashboard.",
                kind="privacy_assignment", notification_type="account",
                related_id=item.pk, related_type="privacy_request",
            )
    messages.success(request, f"Privacy request #{item.pk} was assigned to {assignee.username}.")
    return redirect("support:staff_supervisor_control_centre")
