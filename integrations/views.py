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


from django.utils import timezone
from .models import PartnerOrganisation, PartnershipEnquiry


def partner_network(request):
    """Public directory contains only organisations explicitly verified and published by staff."""
    if request.method == "POST":
        # Honeypot field: silently reject automated submissions.
        if request.POST.get("company_website", "").strip():
            messages.success(request, "Thank you. Your partnership enquiry has been received for review.")
            return redirect("integrations:partner_network")
        required = ("contact_name", "email", "organisation_name", "country", "partnership_type", "message")
        values = {key: request.POST.get(key, "").strip() for key in required}
        valid_types = {value for value, _label in PartnershipEnquiry.Type.choices}
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError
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
    partners = PartnerOrganisation.objects.filter(
        status=PartnerOrganisation.Status.VERIFIED, is_public=True
    )
    return render(request, "integrations/partner_network.html", {
        "partners": partners,
        "partnership_types": PartnershipEnquiry.Type.choices,
    })


@login_required
@staff_member_required
def partnership_enquiries(request):
    enquiries = PartnershipEnquiry.objects.select_related("reviewed_by")
    return render(request, "integrations/partnership_enquiries.html", {"enquiries": enquiries, "status_choices": PartnershipEnquiry.Status.choices})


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
        object_id=str(enquiry.pk), object_repr=str(enquiry)[:200],
        action_flag=CHANGE,
        change_message=f"Partnership enquiry status changed to {new_status}.",
    )
    messages.success(request, "Partnership enquiry status updated.")
    return redirect("integrations:partnership_enquiries")
