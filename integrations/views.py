from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.shortcuts import get_object_or_404, redirect, render
from django.http import JsonResponse, HttpResponse, StreamingHttpResponse
from django.utils import timezone
from django.db import models, transaction
from django.views.decorators.http import require_GET, require_POST
from users.access_control import division_access_required, has_division_access

from .private_storage import verify_private_trade_storage, _build_s3_client
from .trade_uploads import TradeUploadError, store_quarantined_trade_upload
from .models import GeneralMediaAsset, GeneralMediaModerationEvent, GeneralMediaPublicAccessEvent
from .models import (
    IntegrationConnection, IntegrationProvider, PartnerOrganisation,
    PartnershipEnquiry, TradeEnquiry, TradeOpportunity, TradePartyProfile, TradeComplianceReview, TradeEvidenceRecord, TradeEvidenceAccessEvent,
)


def broadcast_directory(request):
    """Public directory contains only verified, explicitly published broadcasters."""
    from .models import BroadcastStation
    stations = BroadcastStation.objects.filter(
        is_verified=True, is_listed=True
    ).order_by("country", "media_type", "name")
    media_type = request.GET.get("type", "").strip()
    country = request.GET.get("country", "").strip()[:80]
    if media_type in {value for value, _label in BroadcastStation.MediaType.choices}:
        stations = stations.filter(media_type=media_type)
    if country:
        stations = stations.filter(country__iexact=country)
    return render(request, "integrations/broadcast_directory.html", {
        "stations": stations,
        "selected_type": media_type,
        "selected_country": country,
        "countries": BroadcastStation.objects.filter(
            is_verified=True, is_listed=True
        ).order_by().values_list("country", flat=True).distinct(),
        "media_types": BroadcastStation.MediaType.choices,
    })


@login_required
def directory(request):
    providers = IntegrationProvider.objects.filter(is_listed=True).prefetch_related("connection")
    return render(request, "integrations/directory.html", {"providers": providers})


@login_required
@staff_member_required
def management(request):
    if not request.user.is_superuser:
        raise PermissionDenied("Only the ETG Group Owner may manage provider connections.")
    connections = IntegrationConnection.objects.select_related("provider", "updated_by").prefetch_related("health_events")
    return render(request, "integrations/management.html", {"connections": connections})


@login_required
@staff_member_required
@require_POST
def update_connection(request, connection_id):
    if not request.user.is_superuser:
        raise PermissionDenied("Only the ETG Group Owner may manage provider connections.")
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
@division_access_required("global-trade", "supervisor")
def partnership_enquiries(request):
    enquiries = PartnershipEnquiry.objects.select_related("reviewed_by")
    return render(request, "integrations/partnership_enquiries.html", {
        "enquiries": enquiries, "status_choices": PartnershipEnquiry.Status.choices,
    })


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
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
@division_access_required("global-trade", "supervisor")
def trade_enquiries(request):
    enquiries = TradeEnquiry.objects.select_related("opportunity", "reviewed_by")
    return render(request, "integrations/trade_enquiries.html", {
        "enquiries": enquiries, "status_choices": TradeEnquiry.Status.choices,
    })


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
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



def trade_party_directory(request):
    profiles = TradePartyProfile.objects.filter(
        verification_status=TradePartyProfile.VerificationStatus.VERIFIED,
        is_public=True,
    ).only("organisation_name", "country", "party_type", "sector", "website_url", "public_description")
    return render(request, "integrations/trade_party_directory.html", {"profiles": profiles})


def trade_party_apply(request):
    if request.method == "POST":
        if request.POST.get("company_website", "").strip():
            messages.success(request, "Your supplier or buyer application has been received.")
            return redirect("integrations:trade_party_apply")
        fields = ("contact_name", "contact_email", "organisation_name", "country", "party_type", "sector", "website_url", "public_description")
        values = {field: request.POST.get(field, "").strip() for field in fields}
        errors = []
        if any(not values[field] for field in ("contact_name", "contact_email", "organisation_name", "country", "party_type", "sector", "public_description")):
            errors.append("Complete all required fields.")
        try:
            validate_email(values["contact_email"])
        except ValidationError:
            errors.append("Enter a valid email address.")
        if values["party_type"] not in {v for v, _ in TradePartyProfile.PartyType.choices}:
            errors.append("Choose supplier, buyer or both.")
        if len(values["public_description"]) > 360:
            errors.append("The public description must be 360 characters or fewer.")
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            profile = TradePartyProfile(**values)
            try:
                profile.full_clean()
                profile.save()
            except ValidationError as exc:
                for field_errors in exc.message_dict.values():
                    for error in field_errors:
                        messages.error(request, error)
            else:
                messages.success(request, "Your application is pending ETG review. It will not appear in the directory unless ETG verifies and publishes it.")
                return redirect("integrations:trade_party_directory")
    return render(request, "integrations/trade_party_apply.html", {
        "party_types": TradePartyProfile.PartyType.choices,
    })


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
def trade_party_reviews(request):
    profiles = TradePartyProfile.objects.select_related("reviewed_by")
    return render(request, "integrations/trade_party_reviews.html", {
        "profiles": profiles,
        "status_choices": TradePartyProfile.VerificationStatus.choices,
    })


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def update_trade_party(request, profile_id):
    profile = get_object_or_404(TradePartyProfile, pk=profile_id)
    status = request.POST.get("verification_status", "")
    allowed = {value for value, _label in TradePartyProfile.VerificationStatus.choices}
    if status not in allowed:
        messages.error(request, "Choose a valid verification status.")
        return redirect("integrations:trade_party_reviews")
    profile.verification_status = status
    profile.is_public = status == TradePartyProfile.VerificationStatus.VERIFIED and request.POST.get("is_public") == "on"
    profile.private_review_note = request.POST.get("private_review_note", "").strip()[:2000]
    profile.reviewed_by = request.user
    profile.reviewed_at = timezone.now()
    profile.save()
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(TradePartyProfile).pk,
        object_id=str(profile.pk), object_repr=str(profile)[:200], action_flag=CHANGE,
        change_message=f"Trade party verification status set to {status}; public={profile.is_public}.",
    )
    messages.success(request, "Supplier/buyer review saved.")
    return redirect("integrations:trade_party_reviews")


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
def trade_compliance_reviews(request):
    reviews = TradeComplianceReview.objects.select_related("opportunity", "reviewed_by")
    opportunities = TradeOpportunity.objects.order_by("-created_at")
    return render(request, "integrations/trade_compliance_reviews.html", {
        "reviews": reviews,
        "opportunities": opportunities,
        "status_choices": TradeComplianceReview.Status.choices,
    })


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def create_trade_compliance_review(request):
    opportunity = get_object_or_404(TradeOpportunity, pk=request.POST.get("opportunity"))
    review, created = TradeComplianceReview.objects.get_or_create(opportunity=opportunity)
    if not created:
        messages.info(request, "A compliance review record already exists for this opportunity.")
    else:
        messages.success(request, "Internal compliance review record created.")
    return redirect("integrations:trade_compliance_reviews")


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def update_trade_compliance_review(request, review_id):
    review = get_object_or_404(TradeComplianceReview, pk=review_id)
    status = request.POST.get("status", "")
    if status not in {value for value, _label in TradeComplianceReview.Status.choices}:
        messages.error(request, "Choose a valid review status.")
        return redirect("integrations:trade_compliance_reviews")
    review.status = status
    review.origin_country_checks = request.POST.get("origin_country_checks", "").strip()[:500]
    review.destination_country_checks = request.POST.get("destination_country_checks", "").strip()[:500]
    review.document_checklist = request.POST.get("document_checklist", "").strip()[:2000]
    review.internal_notes = request.POST.get("internal_notes", "").strip()[:3000]
    review.reviewed_by = request.user
    review.reviewed_at = timezone.now()
    review.save()
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(TradeComplianceReview).pk,
        object_id=str(review.pk), object_repr=str(review)[:200], action_flag=CHANGE,
        change_message=f"Internal trade compliance review updated to {status}.",
    )
    messages.success(request, "Internal compliance review updated. This is not a government clearance or legal certification.")
    return redirect("integrations:trade_compliance_reviews")



@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
def trade_evidence_register(request):
    reviews = TradeComplianceReview.objects.select_related("opportunity").prefetch_related("evidence_records")
    evidence_types = TradeEvidenceRecord.DocumentType.choices
    return render(request, "integrations/trade_evidence_register.html", {
        "reviews": reviews,
        "evidence_types": evidence_types,
        "review_statuses": TradeEvidenceRecord.ReviewStatus.choices,
        "storage_enabled": bool(getattr(settings, "ETG_TRADE_STORAGE_ENABLED", False)),
        "storage_bucket_configured": bool(getattr(settings, "ETG_TRADE_STORAGE_BUCKET", "")),
        "uploads_enabled": bool(getattr(settings, "ETG_TRADE_UPLOAD_ENABLED", False)),
        "upload_max_bytes": int(getattr(settings, "ETG_TRADE_UPLOAD_MAX_BYTES", 20 * 1024 * 1024)),
    })


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def create_trade_evidence_record(request):
    compliance_review = get_object_or_404(TradeComplianceReview, pk=request.POST.get("compliance_review"))
    record = TradeEvidenceRecord(
        compliance_review=compliance_review,
        document_type=request.POST.get("document_type", ""),
        title=request.POST.get("title", "").strip(),
        issuing_country=request.POST.get("issuing_country", "").strip(),
        reference_number=request.POST.get("reference_number", "").strip(),
        storage_backend=request.POST.get("storage_backend", "").strip(),
        private_object_key=request.POST.get("private_object_key", "").strip(),
        sha256_checksum=request.POST.get("sha256_checksum", "").strip().lower(),
        content_type=request.POST.get("content_type", "").strip(),
        file_size_bytes=request.POST.get("file_size_bytes") or None,
        recorded_by=request.user,
    )
    try:
        record.full_clean()
        record.save()
    except (ValidationError, ValueError) as exc:
        if hasattr(exc, "message_dict"):
            errors = [message for values in exc.message_dict.values() for message in values]
        elif hasattr(exc, "messages"):
            errors = list(exc.messages)
        else:
            errors = ["The trade enquiry could not be saved. Check the submitted details."]
        for error in errors:
            messages.error(request, error)
    else:
        LogEntry.objects.log_action(
            user_id=request.user.pk,
            content_type_id=ContentType.objects.get_for_model(TradeEvidenceRecord).pk,
            object_id=str(record.pk), object_repr=str(record)[:200], action_flag=1,
            change_message="Private trade evidence metadata record created.",
        )
        messages.success(request, "Private evidence metadata recorded. No file was uploaded or copied by this form.")
    return redirect("integrations:trade_evidence_register")


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def upload_trade_evidence(request):
    """Upload one staff-submitted document to quarantine and enqueue its scan."""
    if not getattr(settings, "ETG_TRADE_UPLOAD_ENABLED", False):
        messages.error(request, "Secure evidence uploads are currently disabled.")
        return redirect("integrations:trade_evidence_register")
    compliance_review = get_object_or_404(TradeComplianceReview, pk=request.POST.get("compliance_review"))
    uploaded_file = request.FILES.get("evidence_file")
    document_type = request.POST.get("document_type", "")
    title = request.POST.get("title", "").strip()
    issuing_country = request.POST.get("issuing_country", "").strip()[:80]
    reference_number = request.POST.get("reference_number", "").strip()[:120]
    if not uploaded_file:
        messages.error(request, "Choose a document to upload.")
        return redirect("integrations:trade_evidence_register")
    if document_type not in {value for value, _label in TradeEvidenceRecord.DocumentType.choices}:
        messages.error(request, "Choose a valid evidence document type.")
        return redirect("integrations:trade_evidence_register")
    if not title or len(title) > 180:
        messages.error(request, "Enter a document title of 1 to 180 characters.")
        return redirect("integrations:trade_evidence_register")

    stored = None
    try:
        stored = store_quarantined_trade_upload(uploaded_file)
        record = TradeEvidenceRecord(
            compliance_review=compliance_review, document_type=document_type,
            title=title, issuing_country=issuing_country,
            reference_number=reference_number,
            storage_backend=stored["storage_backend"],
            private_object_key=stored["private_object_key"],
            sha256_checksum=stored["sha256_checksum"],
            content_type=stored["content_type"],
            file_size_bytes=stored["file_size_bytes"],
            scan_status=TradeEvidenceRecord.ScanStatus.QUEUED,
            review_status=TradeEvidenceRecord.ReviewStatus.PENDING,
            recorded_by=request.user,
        )
        with transaction.atomic():
            record.full_clean()
            record.save()
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(TradeEvidenceRecord).pk,
                object_id=str(record.pk), object_repr=str(record)[:200],
                action_flag=1,
                change_message="Trade evidence uploaded to private quarantine and queued for malware scanning.",
            )
    except Exception:
        if stored:
            try:
                _build_s3_client().delete_object(
                    Bucket=settings.ETG_TRADE_STORAGE_BUCKET,
                    Key=stored["private_object_key"],
                )
            except Exception:
                pass
        messages.error(request, "The evidence upload could not be completed. Check the file and security configuration.")
    else:
        messages.success(request, "Evidence uploaded to private quarantine and queued for malware scanning. It is not yet approved.")
    return redirect("integrations:trade_evidence_register")


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def update_trade_evidence_record(request, evidence_id):
    record = get_object_or_404(TradeEvidenceRecord, pk=evidence_id)
    status = request.POST.get("review_status", "")
    if status not in {value for value, _label in TradeEvidenceRecord.ReviewStatus.choices}:
        messages.error(request, "Choose a valid evidence review status.")
        return redirect("integrations:trade_evidence_register")
    if status == TradeEvidenceRecord.ReviewStatus.ACCEPTED and record.scan_status != TradeEvidenceRecord.ScanStatus.CLEAN:
        messages.error(request, "Evidence cannot be accepted until the trusted malware scanner reports clean.")
        return redirect("integrations:trade_evidence_register")
    record.review_status = status
    record.private_review_note = request.POST.get("private_review_note", "").strip()[:2000]
    record.reviewed_by = request.user
    record.reviewed_at = timezone.now()
    record.full_clean()
    record.save(update_fields=("review_status", "private_review_note", "reviewed_by", "reviewed_at", "updated_at"))
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(TradeEvidenceRecord).pk,
        object_id=str(record.pk), object_repr=str(record)[:200], action_flag=CHANGE,
        change_message=f"Private evidence review status set to {status}.",
    )
    messages.success(request, "Evidence review status saved.")
    return redirect("integrations:trade_evidence_register")



@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_POST
def verify_trade_storage(request):
    result = verify_private_trade_storage()
    check_summary = ", ".join(
        f"{name}={'pass' if passed else 'fail'}"
        for name, passed in result.get("checks", {}).items()
    )
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=None,
        object_id="trade-storage",
        object_repr="ETG private trade storage verification",
        action_flag=CHANGE,
        change_message=f"Storage verification ready={result['ready']}; {check_summary or 'no provider checks executed'}.",
    )
    if result["ready"]:
        messages.success(request, result["message"])
    else:
        messages.warning(request, result["message"])
    return redirect("integrations:trade_evidence_register")


@login_required
@staff_member_required
@division_access_required("global-trade", "supervisor")
@require_GET
def retrieve_trade_evidence(request, evidence_id):
    """Stream approved evidence to authorised staff and append an access audit event."""
    from django.http import HttpResponse, StreamingHttpResponse

    record = get_object_or_404(TradeEvidenceRecord, pk=evidence_id)
    if (
        record.storage_backend != "s3-approved"
        or not record.private_object_key.startswith("approved/")
        or record.private_object_key == "approved/"
        or record.scan_status != TradeEvidenceRecord.ScanStatus.CLEAN
        or record.review_status != TradeEvidenceRecord.ReviewStatus.ACCEPTED
        or record.storage_deletion_status != "active"
        or record.storage_deleted_at is not None
    ):
        return HttpResponse("Document is not available for secure retrieval.", status=404)

    client = _build_s3_client()
    verification = verify_private_trade_storage(client=client)
    if not verification.get("ready"):
        return HttpResponse("Secure document storage is unavailable.", status=503)

    bucket = settings.ETG_TRADE_STORAGE_BUCKET
    key = record.private_object_key
    body = None
    try:
        metadata = client.head_object(Bucket=bucket, Key=key)
        object_metadata = metadata.get("Metadata", {})
        if not metadata.get("ETag"):
            return HttpResponse("Document integrity verification failed.", status=503)
        if (
            metadata.get("ContentLength") != record.file_size_bytes
            or object_metadata.get("sha256", "").lower() != record.sha256_checksum.lower()
        ):
            return HttpResponse("Document integrity verification failed.", status=503)
        result = client.get_object(Bucket=bucket, Key=key, IfMatch=metadata.get("ETag"))
        body = result["Body"]
        TradeEvidenceAccessEvent.objects.create(
            evidence=record,
            accessed_by=request.user,
            storage_key=key,
            delivery_method="authenticated_stream",
        )
    except Exception:
        if body is not None:
            try:
                body.close()
            except Exception:
                pass
        return HttpResponse("Secure document retrieval failed.", status=503)

    def stream_document():
        try:
            for chunk in body.iter_chunks(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            body.close()

    response = StreamingHttpResponse(
        stream_document(),
        content_type="application/octet-stream",
    )
    response["Content-Disposition"] = f'attachment; filename="trade-evidence-{record.pk}.bin"'
    response["Content-Length"] = str(record.file_size_bytes)
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    return response



@login_required
def general_media_moderation_center(request):
    """Media-supervisor review workspace; never exposes private object keys or file URLs."""
    from django.core.exceptions import PermissionDenied, ValidationError
    if not has_division_access(request.user, "media", "supervisor"):
        raise PermissionDenied("ETG Media supervisor access is required.")
    from .general_media_moderation import (
        moderate_general_media_asset, release_approved_general_media_asset,
    )

    if request.method == "POST":
        asset_id = request.POST.get("asset_id", "").strip()
        action = request.POST.get("action", "").strip()
        note = request.POST.get("note", "").strip()
        asset = get_object_or_404(GeneralMediaAsset, pk=asset_id)
        try:
            if action in {"approve", "reject"}:
                moderate_general_media_asset(
                    asset.pk, actor=request.user, decision=action, note=note,
                )
                messages.success(request, "Media moderation decision recorded.")
            elif action == "release":
                release_approved_general_media_asset(
                    asset.pk, actor=request.user, note=note,
                )
                messages.success(request, "Media marked released. Public delivery is not enabled by this action.")
            else:
                messages.error(request, "Choose a valid moderation action.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        except PermissionDenied:
            messages.error(request, "You are not authorised to moderate this media.")
        return redirect("general_media_moderation_center")

    status_filter = request.GET.get("status", "").strip()
    allowed_statuses = {value for value, _label in GeneralMediaAsset.ProcessingStatus.choices}
    assets = GeneralMediaAsset.objects.select_related(
        "owner", "created_by", "moderation_reviewed_by",
    ).prefetch_related("moderation_events__actor", "scan_events")
    if status_filter in allowed_statuses:
        assets = assets.filter(processing_status=status_filter)
    assets = assets[:100]
    # Operational counters expose aggregate workflow health only, never asset
    # locations, identities, checksums, or individual customer activity.
    status_counts = GeneralMediaAsset.objects.aggregate(
        total=models.Count("id"),
        queued=models.Count("id", filter=models.Q(processing_status=GeneralMediaAsset.ProcessingStatus.QUEUED)),
        scanning=models.Count("id", filter=models.Q(processing_status=GeneralMediaAsset.ProcessingStatus.SCANNING)),
        scan_errors=models.Count("id", filter=models.Q(processing_status=GeneralMediaAsset.ProcessingStatus.ERROR)),
        infected=models.Count("id", filter=models.Q(processing_status=GeneralMediaAsset.ProcessingStatus.INFECTED)),
        pending_moderation=models.Count("id", filter=models.Q(processing_status=GeneralMediaAsset.ProcessingStatus.CLEAN, moderation_status=GeneralMediaAsset.ModerationStatus.PENDING)),
        released=models.Count("id", filter=models.Q(processing_status=GeneralMediaAsset.ProcessingStatus.RELEASED)),
    )
    day_ago = timezone.now() - timedelta(hours=24)
    recent_public_deliveries = GeneralMediaPublicAccessEvent.objects.filter(
        delivered_at__gte=day_ago,
    ).count()
    return render(request, "integrations/general_media_moderation_center.html", {
        "assets": assets,
        "status_filter": status_filter if status_filter in allowed_statuses else "",
        "status_choices": GeneralMediaAsset.ProcessingStatus.choices,
        "moderation_actions": GeneralMediaModerationEvent.Action.choices,
        "status_counts": status_counts,
        "recent_public_deliveries": recent_public_deliveries,
        # These are configuration switches only, not live provider/scanner health.
        "media_storage_enabled": bool(getattr(settings, "ETG_MEDIA_STORAGE_ENABLED", False)),
        "media_scanning_enabled": bool(getattr(settings, "ETG_MEDIA_SCAN_ENABLED", False)),
    })


@login_required
@require_GET
def general_media_moderation_api(request):
    """Bounded staff queue API with deliberately minimised asset metadata."""
    if not has_division_access(request.user, "media", "supervisor"):
        return JsonResponse({"detail": "ETG Media supervisor access required."}, status=403)
    status_filter = request.GET.get("status", "").strip()
    allowed = {value for value, _label in GeneralMediaAsset.ProcessingStatus.choices}
    queryset = GeneralMediaAsset.objects.all()
    if status_filter:
        if status_filter not in allowed:
            return JsonResponse({"detail": "Invalid processing status."}, status=400)
        queryset = queryset.filter(processing_status=status_filter)
    try:
        limit = int(request.GET.get("limit", "50"))
    except (TypeError, ValueError):
        return JsonResponse({"detail": "Limit must be an integer."}, status=400)
    if not 1 <= limit <= 100:
        return JsonResponse({"detail": "Limit must be between 1 and 100."}, status=400)
    rows = []
    for asset in queryset[:limit]:
        rows.append({
            "id": asset.pk,
            "asset_type": asset.asset_type,
            "content_type": asset.content_type,
            "file_size_bytes": asset.file_size_bytes,
            "processing_status": asset.processing_status,
            "moderation_status": asset.moderation_status,
            "scan_attempts": asset.scan_attempts,
            "scanned_at": asset.scanned_at.isoformat() if asset.scanned_at else None,
            "moderation_reviewed_at": asset.moderation_reviewed_at.isoformat() if asset.moderation_reviewed_at else None,
            "created_at": asset.created_at.isoformat(),
        })
    return JsonResponse({"count": len(rows), "results": rows})


@login_required
@require_POST
def general_media_moderation_action_api(request, asset_id):
    """Staff-only action API; private object locations are never accepted or returned."""
    from django.core.exceptions import PermissionDenied, ValidationError
    from .general_media_moderation import (
        moderate_general_media_asset, release_approved_general_media_asset,
    )
    if not has_division_access(request.user, "media", "supervisor"):
        return JsonResponse({"detail": "ETG Media supervisor access required."}, status=403)
    asset = get_object_or_404(GeneralMediaAsset, pk=asset_id)
    action = request.POST.get("action", "").strip()
    note = request.POST.get("note", "").strip()
    try:
        if action in {"approve", "reject"}:
            result = moderate_general_media_asset(
                asset.pk, actor=request.user, decision=action, note=note,
            )
        elif action == "release":
            result = release_approved_general_media_asset(
                asset.pk, actor=request.user, note=note,
            )
        else:
            return JsonResponse({"detail": "Choose approve, reject or release."}, status=400)
    except ValidationError as exc:
        return JsonResponse({"detail": exc.messages}, status=400)
    except PermissionDenied:
        return JsonResponse({"detail": "You are not authorised to moderate this media."}, status=403)
    return JsonResponse({
        "id": result.pk,
        "processing_status": result.processing_status,
        "moderation_status": result.moderation_status,
        "released_at": result.released_at.isoformat() if result.released_at else None,
    })


@login_required
@require_GET
def retrieve_general_media(request, asset_id):
    """Authenticated owner/staff retrieval; only released media can be streamed."""
    from django.core.exceptions import PermissionDenied
    from .general_media_retrieval import (
        GeneralMediaRetrievalError, open_released_general_media_asset,
    )
    try:
        asset, body = open_released_general_media_asset(
            asset_id, actor=request.user,
        )
    except PermissionDenied:
        return HttpResponse("Media is not available to this account.", status=403)
    except GeneralMediaRetrievalError:
        return HttpResponse("Secure media retrieval is unavailable.", status=404)

    def stream_media():
        try:
            for chunk in body.iter_chunks(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            body.close()

    response = StreamingHttpResponse(
        stream_media(), content_type="application/octet-stream",
    )
    response["Content-Disposition"] = f'attachment; filename="etg-media-{asset.pk}.bin"'
    response["Content-Length"] = str(asset.file_size_bytes)
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    response["Content-Security-Policy"] = "sandbox"
    return response


@login_required
def export_operational_incidents(request):
    """Download a bounded, role-protected CSV of non-identity incident metadata."""
    import csv
    from django.core.exceptions import PermissionDenied
    from django.http import HttpResponse
    from users.access_control import has_division_access
    from .models import ETGOperationalIncident

    if not has_division_access(request.user, "infrastructure", "viewer"):
        raise PermissionDenied("Infrastructure viewer access is required.")

    queryset = ETGOperationalIncident.objects.all()
    status_filter = request.GET.get("status", "").strip()
    severity_filter = request.GET.get("severity", "").strip()
    if status_filter in ETGOperationalIncident.Status.values:
        queryset = queryset.filter(status=status_filter)
    if severity_filter in ETGOperationalIncident.Severity.values:
        queryset = queryset.filter(severity=severity_filter)

    rows = queryset.order_by("-created_at", "-pk").values_list(
        "title", "source", "severity", "status", "created_at",
        "acknowledged_at", "resolved_at",
    )[:5000]

    def safe_cell(value):
        value = "" if value is None else str(value)
        # Prevent spreadsheet formula execution, including after leading whitespace.
        if value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="etg-operational-incidents.csv"'
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["X-Content-Type-Options"] = "nosniff"
    response["X-Export-Max-Rows"] = "5000"
    writer = csv.writer(response)
    writer.writerow(("Title", "Source", "Severity", "Status", "Created at", "Acknowledged at", "Resolved at"))
    for row in rows:
        writer.writerow([safe_cell(value.isoformat() if hasattr(value, "isoformat") else value) for value in row])
    return response


@login_required
def operational_incident_center(request):
    """Infrastructure-scoped incident register with audited lifecycle actions."""
    from django.contrib import messages
    from django.contrib.auth import get_user_model
    from django.core.exceptions import PermissionDenied
    from django.shortcuts import redirect, render
    from users.access_control import has_division_access
    from .models import ETGOperationalIncident
    from .operational_incidents import (
        acknowledge_operational_incident, assign_operational_incident,
        create_operational_incident, resolve_operational_incident,
        reopen_operational_incident,
    )

    if not has_division_access(request.user, "infrastructure", "viewer"):
        raise PermissionDenied("Infrastructure viewer access is required.")

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        try:
            if action == "create":
                create_operational_incident(
                    actor=request.user, title=request.POST.get("title"),
                    summary=request.POST.get("summary"), source=request.POST.get("source"),
                    severity=request.POST.get("severity", "medium"),
                )
                messages.success(request, "Incident recorded.")
            elif action == "acknowledge":
                acknowledge_operational_incident(
                    incident_id=int(request.POST.get("incident_id", "0")),
                    actor=request.user, note=request.POST.get("note", ""),
                )
                messages.success(request, "Incident acknowledged.")
            elif action == "assign":
                assignee = get_user_model().objects.get(pk=int(request.POST.get("assignee_id", "0")))
                assign_operational_incident(
                    incident_id=int(request.POST.get("incident_id", "0")),
                    actor=request.user, assignee=assignee,
                )
                messages.success(request, "Incident assignment updated.")
            elif action == "resolve":
                resolve_operational_incident(
                    incident_id=int(request.POST.get("incident_id", "0")),
                    actor=request.user, note=request.POST.get("note", ""),
                )
                messages.success(request, "Incident resolution recorded.")
            elif action == "reopen":
                reopen_operational_incident(
                    incident_id=int(request.POST.get("incident_id", "0")),
                    actor=request.user, note=request.POST.get("note", ""),
                )
                messages.success(request, "Incident reopened.")
            else:
                raise ValidationError("Unsupported incident action.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        except PermissionDenied:
            messages.error(request, "You are not authorised to perform this incident action.")
        except (ValueError, get_user_model().DoesNotExist, ETGOperationalIncident.DoesNotExist):
            messages.error(request, "The incident action could not be completed.")
        return redirect("integrations:operational_incident_center")

    infrastructure_assignees = get_user_model().objects.filter(
        is_staff=True,
        groups__name__in=(
            "ETG:DIVISION:infrastructure:staff",
            "ETG:DIVISION:infrastructure:supervisor",
            "ETG:DIVISION:infrastructure:owner",
            "ETG:GROUP:ADMIN",
        ),
    ).distinct().order_by("username")
    status_filter = request.GET.get("status", "").strip()
    severity_filter = request.GET.get("severity", "").strip()
    incident_queryset = ETGOperationalIncident.objects.all()
    if status_filter in ETGOperationalIncident.Status.values:
        incident_queryset = incident_queryset.filter(status=status_filter)
    else:
        status_filter = ""
    if severity_filter in ETGOperationalIncident.Severity.values:
        incident_queryset = incident_queryset.filter(severity=severity_filter)
    else:
        severity_filter = ""
    incidents = (
        incident_queryset.select_related(
            "created_by", "assigned_to", "acknowledged_by", "resolved_by",
        ).prefetch_related("events__actor")[:100]
    )
    incident_counts = {
        "open": ETGOperationalIncident.objects.filter(status=ETGOperationalIncident.Status.OPEN).count(),
        "acknowledged": ETGOperationalIncident.objects.filter(status=ETGOperationalIncident.Status.ACKNOWLEDGED).count(),
        "resolved": ETGOperationalIncident.objects.filter(status=ETGOperationalIncident.Status.RESOLVED).count(),
    }

    # Reporting window and age thresholds are descriptive operational indicators,
    # not contractual SLAs. Duration samples are bounded to protect the dashboard.
    now = timezone.now()
    window_start = now - timedelta(days=30)
    day_ago = now - timedelta(hours=24)
    recent_incidents = ETGOperationalIncident.objects.filter(created_at__gte=window_start)
    open_over_24h = ETGOperationalIncident.objects.filter(
        status=ETGOperationalIncident.Status.OPEN, created_at__lt=day_ago,
    ).count()
    high_priority_open = ETGOperationalIncident.objects.filter(
        status__in=(ETGOperationalIncident.Status.OPEN, ETGOperationalIncident.Status.ACKNOWLEDGED),
        severity__in=(ETGOperationalIncident.Severity.HIGH, ETGOperationalIncident.Severity.CRITICAL),
    ).count()

    def average_minutes(queryset, end_field):
        samples = queryset.exclude(**{f"{end_field}__isnull": True}).filter(
            **{f"{end_field}__gte": models.F("created_at")}
        ).order_by(f"-{end_field}").values_list("created_at", end_field)[:5000]
        durations = [(ended - started).total_seconds() / 60 for started, ended in samples]
        return round(sum(durations) / len(durations), 1) if durations else None

    acknowledged_sample = recent_incidents.filter(acknowledged_at__isnull=False)
    resolved_sample = recent_incidents.filter(resolved_at__isnull=False)
    incident_metrics = {
        "created_30d": recent_incidents.count(),
        "created_24h": ETGOperationalIncident.objects.filter(created_at__gte=day_ago).count(),
        "open_over_24h": open_over_24h,
        "high_priority_open": high_priority_open,
        "average_ack_minutes": average_minutes(acknowledged_sample, "acknowledged_at"),
        "average_resolution_minutes": average_minutes(resolved_sample, "resolved_at"),
    }

    # Use only the latest heartbeat for each worker name. Instance identifiers
    # and host/process metadata are intentionally never sent to the template.
    from .models import ETGWorkerHeartbeat
    freshness_seconds = max(30, int(getattr(settings, "ETG_WORKER_HEARTBEAT_STALE_SECONDS", 180)))
    worker_health = {"tracked": 0, "running": 0, "stale": 0, "error": 0, "stopped": 0, "not_reporting": 0}
    latest_heartbeat = ETGWorkerHeartbeat.objects.filter(
        worker_name=models.OuterRef("worker_name"),
    ).order_by("-last_seen_at", "-pk")
    latest_workers = ETGWorkerHeartbeat.objects.values("worker_name").distinct().annotate(
        latest_status=models.Subquery(latest_heartbeat.values("status")[:1]),
        latest_seen=models.Subquery(latest_heartbeat.values("last_seen_at")[:1]),
    )
    for latest in latest_workers:
        worker_health["tracked"] += 1
        if latest["latest_status"] == ETGWorkerHeartbeat.Status.ERROR:
            worker_health["error"] += 1
        elif latest["latest_status"] == ETGWorkerHeartbeat.Status.STOPPED:
            worker_health["stopped"] += 1
        elif latest["latest_status"] == ETGWorkerHeartbeat.Status.RUNNING:
            if latest["latest_seen"] < now - timedelta(seconds=freshness_seconds):
                worker_health["stale"] += 1
            else:
                worker_health["running"] += 1
        else:
            worker_health["not_reporting"] += 1

    return render(request, "integrations/operational_incident_center.html", {
        "incidents": incidents,
        "status_filter": status_filter,
        "severity_filter": severity_filter,
        "incident_counts": incident_counts,
        "incident_metrics": incident_metrics,
        "worker_health": worker_health,
        "reporting_window_days": 30,
        "can_manage": has_division_access(request.user, "infrastructure", "staff"),
        "can_resolve": has_division_access(request.user, "infrastructure", "supervisor"),
        "severity_choices": ETGOperationalIncident.Severity.choices,
        "status_choices": ETGOperationalIncident.Status.choices,
        "infrastructure_assignees": infrastructure_assignees,
    })
