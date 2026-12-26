from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.db import models
from django.views.decorators.http import require_POST

from .models import (
    IntegrationConnection, IntegrationProvider, PartnerOrganisation,
    PartnershipEnquiry, TradeEnquiry, TradeOpportunity,
)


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


def partner_network(request):
    """Public directory contains only organisations explicitly verified and published by staff."""
    if request.method == "POST":
        if request.POST.get("company_website", "").strip():
            messages.success(request, "Thank you. Your partnership enquiry has been received for review.")
            return redirect("integrations:partner_network")
        required = ("contact_name", "email", "organisation_name", "country", "partnership_type", "message")
        values = {key: request.POST.get(key, "").strip() for key in required}
        valid_types = {value for value, _label in PartnershipEnquiry.Type.choices}
        errors = []
        if any(not values[key] for key in required):
            errors.append("Complete all required fields.")
        try:
            validate_email(values["email"])
        except ValidationError:
            errors.append("Enter a valid email address.")
        if values["partnership_type"] not in valid_types:
            errors.append("Choose a valid partnership area.")
        if len(values["message"]) > 2000:
            errors.append("Your message must be 2,000 characters or fewer.")
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            PartnershipEnquiry.objects.create(**values)
            messages.success(request, "Your partnership enquiry has been received. ETG will review it; submission does not mean a partnership is approved.")
            return redirect("integrations:partner_network")
    partners = PartnerOrganisation.objects.filter(status=PartnerOrganisation.Status.VERIFIED, is_public=True)
    return render(request, "integrations/partner_network.html", {
        "partners": partners, "partnership_types": PartnershipEnquiry.Type.choices,
    })


@login_required
@staff_member_required
def partnership_enquiries(request):
    enquiries = PartnershipEnquiry.objects.select_related("reviewed_by")
    return render(request, "integrations/partnership_enquiries.html", {
        "enquiries": enquiries, "status_choices": PartnershipEnquiry.Status.choices,
    })


@login_required
@staff_member_required
@require_POST
def update_partnership_enquiry(request, enquiry_id):
    enquiry = get_object_or_404(PartnershipEnquiry, pk=enquiry_id)
    allowed = {value for value, _label in PartnershipEnquiry.Status.choices}
    new_status = request.POST.get("status", "")
    if new_status not in allowed:
        messages.error(request, "Choose a valid enquiry status.")
        return redirect("integrations:partnership_enquiries")
    enquiry.status = new_status
    enquiry.reviewed_by = request.user
    enquiry.reviewed_at = timezone.now()
    enquiry.save(update_fields=("status", "reviewed_by", "reviewed_at"))
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(PartnershipEnquiry).pk,
        object_id=str(enquiry.pk), object_repr=str(enquiry)[:200], action_flag=CHANGE,
        change_message=f"Partnership enquiry status changed to {new_status}.",
    )
    messages.success(request, "Partnership enquiry status updated.")
    return redirect("integrations:partnership_enquiries")


def trade_opportunities(request):
    """Show only currently published opportunities; enquiry contact details remain private."""
    if request.method == "POST":
        if request.POST.get("company_website", "").strip():
            messages.success(request, "Thank you. Your trade enquiry has been received for review.")
            return redirect("integrations:trade_opportunities")
        values = {
            "contact_name": request.POST.get("contact_name", "").strip(),
            "email": request.POST.get("email", "").strip(),
            "organisation_name": request.POST.get("organisation_name", "").strip(),
            "country": request.POST.get("country", "").strip(),
            "enquiry_type": request.POST.get("enquiry_type", "").strip(),
            "message": request.POST.get("message", "").strip(),
        }
        opportunity_id = request.POST.get("opportunity", "").strip()
        opportunity = None
        if opportunity_id:
            opportunity = get_object_or_404(
                TradeOpportunity.objects.filter(
                    status=TradeOpportunity.Status.PUBLISHED, is_public=True,
                    published_at__lte=timezone.now(),
                ).filter(models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())),
                pk=opportunity_id,
            )
            values["enquiry_type"] = opportunity.kind
        errors = []
        if not all(values[key] for key in ("contact_name", "email", "country", "enquiry_type", "message")):
            errors.append("Complete all required fields.")
        try:
            validate_email(values["email"])
        except ValidationError:
            errors.append("Enter a valid email address.")
        valid_types = {value for value, _label in TradeOpportunity.Kind.choices}
        if values["enquiry_type"] not in valid_types:
            errors.append("Choose a valid trade enquiry type.")
        if len(values["message"]) > 2000:
            errors.append("Your message must be 2,000 characters or fewer.")
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            TradeEnquiry.objects.create(opportunity=opportunity, **values)
            messages.success(request, "Your trade enquiry has been received for review. Submission does not confirm a supplier, buyer, contract or transaction.")
            return redirect("integrations:trade_opportunities")
    opportunities = TradeOpportunity.objects.filter(
        status=TradeOpportunity.Status.PUBLISHED, is_public=True,
        published_at__lte=timezone.now(),
    ).filter(
        models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=timezone.localdate())
    )
    return render(request, "integrations/trade_opportunities.html", {
        "opportunities": opportunities,
        "trade_kinds": TradeOpportunity.Kind.choices,
    })


@login_required
@staff_member_required
def trade_enquiries(request):
    enquiries = TradeEnquiry.objects.select_related("opportunity", "reviewed_by")
    return render(request, "integrations/trade_enquiries.html", {
        "enquiries": enquiries, "status_choices": TradeEnquiry.Status.choices,
    })


@login_required
@staff_member_required
@require_POST
def update_trade_enquiry(request, enquiry_id):
    enquiry = get_object_or_404(TradeEnquiry, pk=enquiry_id)
    allowed = {value for value, _label in TradeEnquiry.Status.choices}
    new_status = request.POST.get("status", "")
    if new_status not in allowed:
        messages.error(request, "Choose a valid trade enquiry status.")
        return redirect("integrations:trade_enquiries")
    enquiry.status = new_status
    enquiry.reviewed_by = request.user
    enquiry.reviewed_at = timezone.now()
    enquiry.save(update_fields=("status", "reviewed_by", "reviewed_at"))
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(TradeEnquiry).pk,
        object_id=str(enquiry.pk), object_repr=str(enquiry)[:200], action_flag=CHANGE,
        change_message=f"Trade enquiry status changed to {new_status}.",
    )
    messages.success(request, "Trade enquiry status updated.")
    return redirect("integrations:trade_enquiries")
