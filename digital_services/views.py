from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.http import require_POST

from .models import ServiceOffering, ServiceRequest


def service_catalog(request):
    offerings = ServiceOffering.objects.filter(is_active=True)
    return render(request, "digital_services/catalog.html", {"offerings": offerings})


def service_detail(request, slug):
    offering = get_object_or_404(ServiceOffering, slug=slug, is_active=True)
    return render(request, "digital_services/detail.html", {"offering": offering})


@login_required
@require_POST
def submit_service_request(request, slug):
    offering = get_object_or_404(ServiceOffering, slug=slug, is_active=True)
    project_title = request.POST.get("project_title", "").strip()
    requirements = request.POST.get("requirements", "").strip()
    contact_email = request.POST.get("contact_email", "").strip()
    contact_phone = request.POST.get("contact_phone", "").strip()
    if not project_title or len(project_title) > 160 or not requirements or len(requirements) > 4000:
        messages.error(request, "Enter a project title and requirements (up to 4,000 characters).")
        return redirect("digital_services:detail", slug=slug)
    if len(contact_phone) > 32:
        messages.error(request, "Phone number is too long.")
        return redirect("digital_services:detail", slug=slug)
    if not contact_email:
        contact_email = request.user.email
    if contact_email:
        try:
            validate_email(contact_email)
        except ValidationError:
            messages.error(request, "Enter a valid contact email address.")
            return redirect("digital_services:detail", slug=slug)
    recent_requests = ServiceRequest.objects.filter(
        customer=request.user, created_at__gte=timezone.now() - timedelta(hours=1)
    ).count()
    if recent_requests >= 5:
        messages.error(request, "You have reached the service enquiry limit. Please try again later.")
        return redirect("digital_services:detail", slug=slug)
    ServiceRequest.objects.create(
        customer=request.user, offering=offering, project_title=project_title,
        requirements=requirements, contact_email=contact_email, contact_phone=contact_phone,
    )
    messages.success(request, "Your service enquiry has been submitted. The ETG team will review it.")
    return redirect("digital_services:my_requests")


@login_required
def my_service_requests(request):
    requests = ServiceRequest.objects.filter(customer=request.user).select_related("offering")
    return render(request, "digital_services/my_requests.html", {"service_requests": requests})
