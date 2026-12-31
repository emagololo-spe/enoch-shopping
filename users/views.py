from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, viewsets
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.response import Response
from rest_framework import status
from .serializers import UserSerializer
from .throttles import (
    LoginRateThrottle,
    VerificationConfirmRateThrottle,
    VerificationRequestRateThrottle,
    RegisterRateThrottle,
    CustomerQrRotationRateThrottle,
    CustomerQrVerificationRateThrottle,
)

User = get_user_model()


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("-date_joined")
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    # Account creation is handled by the dedicated registration endpoint.
    # Users may only view/update their own profile; staff may list users.
    http_method_names = ["get", "put", "patch", "head", "options"]

    def get_queryset(self):
        actor = self.request.user
        if actor.is_superuser or actor.groups.filter(name="ETG:GROUP:ADMIN").exists():
            return User.objects.all().order_by("-date_joined", "-pk")
        if actor.is_staff and actor.groups.filter(name="ETG:GROUP:HR").exists():
            # HR may manage staff records, but must not browse marketplace
            # customer/seller accounts through this general-purpose endpoint.
            return User.objects.filter(is_staff=True).order_by("-date_joined", "-pk")
        # Ordinary staff, sellers and customers can access only their own
        # profile. Division scope is enforced by each dedicated business API.
        return User.objects.filter(pk=actor.pk).order_by("-date_joined", "-pk")

    def perform_update(self, serializer):
        from rest_framework.exceptions import PermissionDenied

        target = self.get_object()
        actor = self.request.user
        if target.pk != actor.pk and not (
            actor.is_superuser or actor.groups.filter(name="ETG:GROUP:ADMIN").exists()
        ):
            raise PermissionDenied("Only the Group Owner or global administrator may edit another account through this endpoint.")
        serializer.save()


def _username_for(email, name=""):
    base = "".join(c for c in (name or email.split("@")[0]).lower() if c.isalnum() or c in "._-")[:100] or "user"
    username = base
    i = 1
    while User.objects.filter(username=username).exists():
        i += 1
        username = f"{base}{i}"
    return username


@ensure_csrf_cookie
@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def csrf(request):
    return JsonResponse({"ok": True})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@throttle_classes([RegisterRateThrottle])
def register(request):
    raw_email = request.data.get("email", "")
    password = request.data.get("password", "")
    raw_name = request.data.get("name", "")
    if not isinstance(raw_email, str) or not isinstance(password, str) or not isinstance(raw_name, str):
        return Response({"detail": "Email, name and password must be text values."}, status=400)

    email = raw_email.strip().lower()
    name = raw_name.strip()
    if not email or not password:
        return Response({"detail": "Email and password are required."}, status=400)
    if len(email) > 254 or len(name) > 150:
        return Response({"detail": "Email or name is too long."}, status=400)
    try:
        validate_email(email)
        validate_password(password)
    except ValidationError as exc:
        return Response({"detail": list(exc.messages)}, status=400)

    if User.objects.filter(email__iexact=email).exists():
        return Response({"detail": "An account with that email already exists."}, status=400)
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                username=_username_for(email, name),
                email=email,
                password=password,
                first_name=name,
                role=User.Role.CUSTOMER,
            )
    except IntegrityError:
        # Handles concurrent registrations racing on the unique email constraint.
        return Response({"detail": "An account with that email already exists."}, status=400)

    login(request, user)
    return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


# DRF exempts APIView callbacks by default; public session-auth endpoints
# explicitly opt back into Django CSRF middleware.
register.csrf_exempt = False


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@throttle_classes([LoginRateThrottle])
def login_view(request):
    raw_identifier = request.data.get("identifier") or request.data.get("email") or ""
    password = request.data.get("password") or ""
    if not isinstance(raw_identifier, str) or not isinstance(password, str):
        return Response({"detail": "Email/username and password must be text values."}, status=400)
    identifier = raw_identifier.strip()
    user = User.objects.filter(email=identifier.lower()).first() if "@" in identifier else None
    username = user.username if user else identifier
    authenticated = authenticate(request, username=username, password=password)
    if not authenticated:
        return Response({"detail": "Invalid email/username or password."}, status=400)
    login(request, authenticated)
    return Response(UserSerializer(authenticated).data)


login_view.csrf_exempt = False


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def logout_view(request):
    logout(request)
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def me(request):
    return Response(UserSerializer(request.user).data)

@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([VerificationRequestRateThrottle])
def request_verification_code(request):
    from .models import OneTimeCode
    from .verification import issue_code

    channel = str(request.data.get("channel", "email")).lower()
    if channel not in {OneTimeCode.Channel.EMAIL, OneTimeCode.Channel.SMS}:
        return Response({"detail": "Choose email or sms."}, status=400)
    if channel == OneTimeCode.Channel.EMAIL:
        destination = request.user.email
        purpose = OneTimeCode.Purpose.VERIFY_EMAIL
    else:
        destination = request.user.phone
        purpose = OneTimeCode.Purpose.VERIFY_PHONE
        if not destination:
            return Response({"detail": "Add a phone number to your profile before requesting SMS verification."}, status=400)
    try:
        issue_code(user=request.user, channel=channel, purpose=purpose, destination=destination)
    except ValueError:
        return Response({"detail": "The verification request limit was reached. Please wait before trying again."}, status=429)
    except Exception:
        return Response({"detail": "This delivery channel is not available yet. Try the other channel or contact ETG support."}, status=503)
    return Response({
        "ok": True,
        "channel": channel,
        "destination_hint": destination[:2] + "***" + destination[-4:],
        "expires_in_seconds": 300,
        "detail": "Verification code sent. Never share this code.",
    }, status=202)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([VerificationConfirmRateThrottle])
def confirm_verification_code(request):
    from .models import OneTimeCode
    from .verification import consume_code, create_qr_credential

    purpose = str(request.data.get("purpose", "")).lower()
    if purpose not in {OneTimeCode.Purpose.VERIFY_EMAIL, OneTimeCode.Purpose.VERIFY_PHONE}:
        return Response({"detail": "Unsupported verification purpose."}, status=400)
    record = consume_code(user=request.user, code=request.data.get("code"), purpose=purpose)
    if not record:
        return Response({"detail": "Invalid, expired or already-used code."}, status=400)
    expected_destination = request.user.email if purpose == OneTimeCode.Purpose.VERIFY_EMAIL else request.user.phone
    if record.destination != expected_destination:
        return Response({"detail": "The verified contact no longer matches this account. Request a new code."}, status=400)
    if purpose == OneTimeCode.Purpose.VERIFY_EMAIL:
        request.user.email_verified = True
        request.user.save(update_fields=["email_verified"])
    else:
        request.user.phone_verified = True
        request.user.save(update_fields=["phone_verified"])
    credential, qr_image = create_qr_credential(request.user)
    return Response({
        "ok": True,
        "email_verified": request.user.email_verified,
        "phone_verified": request.user.phone_verified,
        "customer_qr": {
            "image": qr_image,
            "expires_at": credential.expires_at,
            "hint": credential.token_hint,
        },
        "detail": "Contact verified. Your ETG customer QR credential has been created.",
    })


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([CustomerQrRotationRateThrottle])
def refresh_customer_qr(request):
    from .verification import create_qr_credential
    if not (request.user.email_verified or request.user.phone_verified):
        return Response({"detail": "Verify your email or phone before creating a customer QR."}, status=403)
    credential, qr_image = create_qr_credential(request.user)
    return Response({
        "customer_qr": {
            "image": qr_image,
            "expires_at": credential.expires_at,
            "hint": credential.token_hint,
        },
        "detail": "A new QR credential was created. The previous QR is now revoked.",
    })


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([CustomerQrVerificationRateThrottle])
def verify_customer_qr(request):
    from .access_control import has_division_access

    staff_can_scan = any(
        has_division_access(request.user, division, "staff")
        for division in ("customer-care", "shopping", "logistics")
    )
    seller_can_scan = False
    if request.user.is_active and request.user.role == User.Role.SELLER:
        from sellers.models import SellerProfile
        seller_can_scan = SellerProfile.objects.filter(
            user=request.user, status=SellerProfile.Status.VERIFIED,
        ).exists()
    if not (staff_can_scan or seller_can_scan):
        return Response({"detail": "Customer QR scanning requires a verified Seller account or authorised Customer Care, Shopping or Logistics staff access."}, status=403)
    from .verification import verify_qr_token
    payload = request.data.get("payload", "")
    if not isinstance(payload, str) or len(payload) > 256:
        return Response({"valid": False, "detail": "QR payload must be a valid text value within the size limit."}, status=400)
    prefix = "ETG-CUSTOMER-V1:"
    if not payload.startswith(prefix):
        return Response({"valid": False, "detail": "Unrecognised ETG QR format."}, status=400)
    credential = verify_qr_token(payload[len(prefix):])
    if not credential:
        return Response({"valid": False, "detail": "QR credential is invalid, expired or revoked."}, status=404)
    return Response({
        "valid": True,
        "customer_reference": f"ETG-C-{credential.user_id:06d}",
        "verified_at": credential.last_used_at,
        "detail": "Valid ETG customer account credential. This does not by itself authorise payment, collection or delivery.",
    })


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([CustomerQrRotationRateThrottle])
def revoke_customer_qr(request):
    from django.utils import timezone
    from django.db import transaction
    from .models import CustomerVerificationCredential
    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.pk)
        updated = CustomerVerificationCredential.objects.filter(
            user=request.user, revoked_at__isnull=True
        ).update(revoked_at=timezone.now())
    return Response({"ok": True, "revoked_credentials": updated})

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone


@login_required
def customer_security_center(request):
    from .models import CustomerVerificationCredential
    active_credential = CustomerVerificationCredential.objects.filter(
        user=request.user, revoked_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).first()
    return render(request, "users/security_center.html", {
        "active_credential": active_credential,
        "email_verified": request.user.email_verified,
        "phone_verified": request.user.phone_verified,
    })


from django.contrib import messages as django_messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .models import CustomerDataRightsRequest, CustomerDataRightsEvent


@login_required
def customer_privacy_centre(request):
    """Self-service privacy request intake; fulfilment remains a controlled staff process."""
    if request.method == "POST":
        request_type = str(request.POST.get("request_type", "")).strip()
        description = str(request.POST.get("description", "")).strip()
        affected_data = str(request.POST.get("affected_data", "")).strip()
        valid_types = {choice[0] for choice in CustomerDataRightsRequest.RequestType.choices}
        if request_type not in valid_types or not description or len(description) > 3000 or len(affected_data) > 500:
            django_messages.error(request, "Choose a request type and provide a description of no more than 3,000 characters.")
            return redirect("customer_privacy_centre")
        active_statuses = (
            CustomerDataRightsRequest.Status.RECEIVED,
            CustomerDataRightsRequest.Status.REVIEWING,
            CustomerDataRightsRequest.Status.NEEDS_INFORMATION,
            CustomerDataRightsRequest.Status.APPROVED,
        )
        if CustomerDataRightsRequest.objects.filter(
            requester=request.user, status__in=active_statuses
        ).count() >= 5:
            django_messages.error(request, "You already have five open privacy requests. Please wait for ETG to review them.")
            return redirect("customer_privacy_centre")
        with transaction.atomic():
            item = CustomerDataRightsRequest.objects.create(
                requester=request.user,
                request_type=request_type,
                description=description,
                affected_data=affected_data,
            )
            CustomerDataRightsEvent.objects.create(
                request=item, actor=request.user, previous_status="",
                new_status=item.status, note="Customer submitted a privacy-rights request.",
            )
            from .privacy_notifications import notify_privacy_request_customer
            notify_privacy_request_customer(item, received=True)
        django_messages.success(request, f"Your privacy request #{item.pk} has been received. ETG staff will review it.")
        return redirect("customer_privacy_centre")

    requests = CustomerDataRightsRequest.objects.filter(
        requester=request.user
    ).prefetch_related("events")
    return render(request, "users/privacy_centre.html", {
        "privacy_requests": requests,
        "request_types": CustomerDataRightsRequest.RequestType.choices,
    })


@login_required
@require_POST
def withdraw_customer_privacy_request(request, request_id):
    with transaction.atomic():
        item = get_object_or_404(
            CustomerDataRightsRequest.objects.select_for_update(),
            pk=request_id, requester=request.user,
        )
        if item.status != CustomerDataRightsRequest.Status.RECEIVED:
            django_messages.error(request, "Only a newly received request can be withdrawn here. Contact ETG support for help with a request already under review.")
            return redirect("customer_privacy_centre")
        previous = item.status
        item.status = CustomerDataRightsRequest.Status.WITHDRAWN
        item.closed_at = timezone.now()
        item.save(update_fields=("status", "closed_at", "updated_at"))
        CustomerDataRightsEvent.objects.create(
            request=item, actor=request.user, previous_status=previous,
            new_status=item.status, note="Customer withdrew the request before staff review.",
        )
    django_messages.success(request, f"Privacy request #{item.pk} was withdrawn.")
    return redirect("customer_privacy_centre")


@login_required
def customer_privacy_request_queue(request):
    """Staff-only operational queue; not a statutory deadline determination."""
    from datetime import timedelta
    from django.core.exceptions import PermissionDenied
    from .models import CustomerDataRightsRequest
    from .access_control import has_division_access

    if not has_division_access(request.user, "customer-care", "viewer"):
        raise PermissionDenied
    now = timezone.now()
    active = (
        CustomerDataRightsRequest.Status.RECEIVED,
        CustomerDataRightsRequest.Status.REVIEWING,
        CustomerDataRightsRequest.Status.NEEDS_INFORMATION,
        CustomerDataRightsRequest.Status.APPROVED,
    )
    base = CustomerDataRightsRequest.objects.select_related("requester", "assigned_to")
    selected_status = request.GET.get("status", "")
    selected_assignment = request.GET.get("assignment", "")
    filtered = base
    valid_statuses = {value for value, label in CustomerDataRightsRequest.Status.choices}
    if selected_status in valid_statuses:
        filtered = filtered.filter(status=selected_status)
    else:
        selected_status = ""
    if selected_assignment == "unassigned":
        filtered = filtered.filter(assigned_to__isnull=True)
    elif selected_assignment == "assigned":
        filtered = filtered.filter(assigned_to__isnull=False)
    else:
        selected_assignment = ""
    items = list(filtered.order_by("received_at")[:200])
    for item in items:
        item.age_days = max(0, (now - item.received_at).days)
    context = {
        "privacy_requests": items,
        "status_choices": CustomerDataRightsRequest.Status.choices,
        "selected_status": selected_status,
        "selected_assignment": selected_assignment,
        "metrics": {
            "open": base.filter(status__in=active).count(),
            "unassigned": base.filter(status__in=active, assigned_to__isnull=True).count(),
            "overdue": base.filter(status__in=active, received_at__lt=now - timedelta(days=7)).count(),
            "completed": base.filter(status=CustomerDataRightsRequest.Status.COMPLETED).count(),
        },
    }
    return render(request, "users/privacy_request_queue.html", context)


@login_required
def etg_access_control_centre(request):
    """Owner-only UI for scoped access and controlled ETG staff invitations."""
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.core.exceptions import PermissionDenied, ValidationError
    from .access_control import DIVISIONS, DIVISION_ROLES, HR_ADMIN_GROUP
    from .etg_invitations import issue_staff_invitation, revoke_staff_invitation
    from .etg_access_services import set_division_access, set_hr_administrator
    from .models import ETGAccessControlEvent, ETGStaffInvitation

    is_group_owner = request.user.is_superuser
    is_hr_admin = (request.user.is_active and request.user.is_staff and request.user.groups.filter(name=HR_ADMIN_GROUP).exists())
    if not (is_group_owner or is_hr_admin):
        raise PermissionDenied

    one_time_invitation_token = ""
    invitation_email = ""
    if request.method == "GET":
        # Consume the one-time display payload on the first redirected GET.
        invitation_payload = request.session.pop("etg_invitation_one_time_display", None)
        if invitation_payload:
            one_time_invitation_token = invitation_payload.get("token", "")
            invitation_email = invitation_payload.get("email", "")

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "issue_invitation":
            invitation_email = request.POST.get("email", "")
            try:
                _invitation, one_time_invitation_token = issue_staff_invitation(
                    owner=request.user,
                    email=invitation_email,
                    division=request.POST.get("division", ""),
                    role=request.POST.get("role", ""),
                )
            except ValidationError as exc:
                django_messages.error(request, "; ".join(exc.messages))
            except PermissionError:
                django_messages.error(request, "You are not authorised to create this staff invitation.")
            else:
                # Post/Redirect/Get prevents browser refresh from issuing a second invite.
                # The raw token exists only in this short-lived session handoff and is
                # removed from the session as soon as the redirected page is rendered.
                request.session["etg_invitation_one_time_display"] = {
                    "token": one_time_invitation_token,
                    "email": _invitation.email,
                }
                django_messages.success(
                    request,
                    "Invitation created. Copy the token now; it will not be displayed again.",
                )
                return redirect("etg_access_control_centre")
        elif action == "revoke_invitation":
            try:
                revoke_staff_invitation(
                    owner=request.user,
                    invitation_id=request.POST.get("invitation_id"),
                )
            except ValidationError as exc:
                django_messages.error(request, "; ".join(exc.messages))
            except (PermissionError, ETGStaffInvitation.DoesNotExist, ValueError):
                django_messages.error(request, "The staff invitation could not be revoked.")
            else:
                django_messages.success(request, "Pending invitation revoked.")
                return redirect("etg_access_control_centre")
        elif action in {"grant_hr_admin", "revoke_hr_admin"}:
            if not is_group_owner:
                raise PermissionDenied
            try:
                target, changed = set_hr_administrator(
                    actor=request.user,
                    target_user_id=request.POST.get("user_id"),
                    enabled=(action == "grant_hr_admin"),
                )
            except ValidationError as exc:
                django_messages.error(request, "; ".join(exc.messages))
                return redirect("etg_access_control_centre")
            except PermissionDenied:
                django_messages.error(request, "You are not authorised to change HR administration access.")
                return redirect("etg_access_control_centre")
            outcome = "granted" if action == "grant_hr_admin" else "revoked"
            message = (
                f"HR administrator authority {outcome} for {target.username}."
                if changed else f"No change: {target.username} already has the requested HR status."
            )
            django_messages.success(request, message)
            return redirect("etg_access_control_centre")
        else:
            if not is_group_owner:
                raise PermissionDenied
            division = request.POST.get("division", "")
            role = request.POST.get("role", "")
            if action not in {"grant", "revoke"}:
                django_messages.error(request, "Choose a valid access-control action.")
                return redirect("etg_access_control_centre")
            try:
                target, changed = set_division_access(
                    actor=request.user,
                    target_user_id=request.POST.get("user_id"),
                    division=division,
                    role=role,
                    enabled=(action == "grant"),
                )
            except ValidationError as exc:
                django_messages.error(request, "; ".join(exc.messages))
                return redirect("etg_access_control_centre")
            except PermissionDenied:
                django_messages.error(request, "You are not authorised to change this division role.")
                return redirect("etg_access_control_centre")
            outcome = "granted" if action == "grant" else "revoked"
            if changed:
                django_messages.success(
                    request,
                    f"{role.title()} access {outcome} for {target.username} in {dict(DIVISIONS)[division]}.",
                )
            else:
                django_messages.info(request, f"No change: {target.username} already has the requested access.")
            return redirect("etg_access_control_centre")

    if is_group_owner:
        staff = User.objects.filter(
            is_staff=True, is_active=True
        ).prefetch_related("groups").order_by("username")
        assignments = []
        for member in staff:
            for group in member.groups.filter(name__startswith="ETG:DIVISION:").order_by("name"):
                parts = group.name.split(":")
                if len(parts) == 4 and parts[2] in dict(DIVISIONS) and parts[3] in DIVISION_ROLES:
                    assignments.append({
                        "user": member,
                        "division": parts[2],
                        "division_label": dict(DIVISIONS)[parts[2]],
                        "role": parts[3],
                    })
        invitations = ETGStaffInvitation.objects.filter(
            accepted_at__isnull=True, revoked_at__isnull=True
        )
        access_events = ETGAccessControlEvent.objects.select_related(
            "actor", "target"
        ).order_by("-occurred_at", "-pk")[:100]
    else:
        # HR recruitment is deliberately limited to invitations HR issued.
        # Do not expose the wider staff directory, division assignments or other
        # recruiters' pending invitee details to delegated HR users.
        staff = User.objects.none()
        assignments = []
        invitations = ETGStaffInvitation.objects.filter(
            invited_by=request.user,
            accepted_at__isnull=True, revoked_at__isnull=True,
        )
        access_events = ETGAccessControlEvent.objects.none()

    return render(request, "users/etg_access_control_centre.html", {
        "is_group_owner": is_group_owner,
        "staff_members": staff,
        "hr_admins": staff.filter(groups__name=HR_ADMIN_GROUP).distinct(),
        "divisions": DIVISIONS,
        "division_roles": DIVISION_ROLES,
        "assignments": assignments,
        "access_events": access_events,
        "invitations": invitations.select_related("invited_by").order_by("-created_at")[:50],
        "one_time_invitation_token": one_time_invitation_token,
        "invitation_email": invitation_email,
    })


@login_required
def etg_invitation_accept(request):
    """Accept a staff invitation only for the signed-in, email-verified account."""
    from django.core.exceptions import ValidationError
    from .etg_invitations import accept_staff_invitation, record_invitation_attempt

    if request.method == "POST":
        if not record_invitation_attempt(remote_addr=request.META.get("REMOTE_ADDR", "")):
            return render(
                request,
                "users/etg_invitation_accept.html",
                {"rate_limited": True},
                status=429,
            )
        try:
            accept_staff_invitation(
                user=request.user,
                token=(request.POST.get("token") or "").strip(),
            )
        except ValidationError:
            django_messages.error(
                request,
                "This invitation is invalid, expired, already used, revoked, or does not match your verified email.",
            )
        else:
            django_messages.success(
                request,
                "Your ETG staff access is active. Sign in to the ETG workspace to continue.",
            )
            return redirect("storefront:etg_dashboard")
    return render(request, "users/etg_invitation_accept.html")


@login_required(login_url="/etg/login/")
def etg_staff_people_centre(request):
    """Self-service attendance and leave; only the group owner sees all staff records."""
    from datetime import date
    from django.core.exceptions import PermissionDenied
    from django.db import IntegrityError, transaction
    from django.shortcuts import get_object_or_404
    from django.utils import timezone
    from .models import ETGStaffAttendance, ETGStaffLeaveRequest, ETGStaffLeaveEvent

    if not request.user.is_staff or not request.user.is_active:
        raise PermissionDenied

    today = timezone.localdate()

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()

        if action in {"check_in", "check_out"}:
            if action == "check_in":
                try:
                    attendance, created = ETGStaffAttendance.objects.get_or_create(
                        staff_member=request.user,
                        work_date=today,
                        defaults={"checked_in_at": timezone.now()},
                    )
                except IntegrityError:
                    created = False
                if not created:
                    django_messages.error(request, "You already have an attendance record for today.")
                else:
                    django_messages.success(request, "Your check-in time has been recorded.")
            else:
                with transaction.atomic():
                    attendance = ETGStaffAttendance.objects.select_for_update().filter(
                        staff_member=request.user, work_date=today,
                    ).first()
                    if attendance is None:
                        django_messages.error(request, "Check in before recording a check-out.")
                    elif attendance.checked_out_at:
                        django_messages.error(request, "You have already checked out today.")
                    elif attendance.checked_in_at > timezone.now():
                        django_messages.error(request, "Check-out cannot be earlier than check-in.")
                    else:
                        attendance.checked_out_at = timezone.now()
                        attendance.save(update_fields=("checked_out_at",))
                        django_messages.success(request, "Your check-out time has been recorded.")
            return redirect("etg_staff_people_centre")

        if action == "request_leave":
            try:
                start_date = date.fromisoformat((request.POST.get("start_date") or "").strip())
                end_date = date.fromisoformat((request.POST.get("end_date") or "").strip())
            except ValueError:
                django_messages.error(request, "Enter valid leave start and end dates.")
                return redirect("etg_staff_people_centre")
            reason = (request.POST.get("reason") or "").strip()
            if start_date < today or end_date < start_date or (end_date - start_date).days > 89 or not reason or len(reason) > 1500:
                django_messages.error(request, "Check the leave dates and provide a reason (maximum 90 days).")
                return redirect("etg_staff_people_centre")
            with transaction.atomic():
                # Serialize submissions per staff member to prevent overlapping
                # requests being created by simultaneous browser submissions.
                User.objects.select_for_update().get(pk=request.user.pk)
                overlap = ETGStaffLeaveRequest.objects.filter(
                    staff_member=request.user,
                    status__in=(ETGStaffLeaveRequest.Status.PENDING, ETGStaffLeaveRequest.Status.APPROVED),
                    start_date__lte=end_date, end_date__gte=start_date,
                ).exists()
                if overlap:
                    django_messages.error(request, "You already have a pending or approved leave request covering those dates.")
                    return redirect("etg_staff_people_centre")
                leave_request = ETGStaffLeaveRequest.objects.create(
                    staff_member=request.user, start_date=start_date,
                    end_date=end_date, reason=reason,
                )
                ETGStaffLeaveEvent.objects.create(
                    request=leave_request, actor=request.user, action="submitted",
                    new_status=leave_request.status, note="Leave request submitted.",
                )
            django_messages.success(request, "Your leave request has been submitted for owner review.")
            return redirect("etg_staff_people_centre")

        if action == "withdraw_leave":
            with transaction.atomic():
                leave_request = get_object_or_404(
                    ETGStaffLeaveRequest.objects.select_for_update(),
                    pk=request.POST.get("request_id"), staff_member=request.user,
                    status=ETGStaffLeaveRequest.Status.PENDING,
                )
                previous = leave_request.status
                leave_request.status = ETGStaffLeaveRequest.Status.WITHDRAWN
                leave_request.reviewed_at = timezone.now()
                leave_request.save(update_fields=("status", "reviewed_at"))
                ETGStaffLeaveEvent.objects.create(
                    request=leave_request, actor=request.user, action="withdrawn",
                    previous_status=previous, new_status=leave_request.status,
                    note="Withdrawn by requesting staff member.",
                )
            django_messages.success(request, "Your pending leave request was withdrawn.")
            return redirect("etg_staff_people_centre")

        if action == "review_leave":
            if not request.user.is_superuser:
                raise PermissionDenied
            decision = (request.POST.get("decision") or "").strip()
            note = (request.POST.get("review_note") or "").strip()
            if decision not in {ETGStaffLeaveRequest.Status.APPROVED, ETGStaffLeaveRequest.Status.REJECTED} or len(note) > 1000:
                django_messages.error(request, "Choose approve or reject and keep the note under 1,000 characters.")
                return redirect("etg_staff_people_centre")
            with transaction.atomic():
                leave_request = get_object_or_404(
                    ETGStaffLeaveRequest.objects.select_for_update(),
                    pk=request.POST.get("request_id"),
                    status=ETGStaffLeaveRequest.Status.PENDING,
                )
                previous = leave_request.status
                leave_request.status = decision
                leave_request.reviewed_by = request.user
                leave_request.reviewed_at = timezone.now()
                leave_request.review_note = note
                leave_request.save(update_fields=("status", "reviewed_by", "reviewed_at", "review_note"))
                ETGStaffLeaveEvent.objects.create(
                    request=leave_request, actor=request.user, action="reviewed",
                    previous_status=previous, new_status=decision, note=note,
                )
            django_messages.success(request, "Leave request decision recorded.")
            return redirect("etg_staff_people_centre")

        django_messages.error(request, "Choose a valid staff operations action.")
        return redirect("etg_staff_people_centre")

    if request.user.is_superuser:
        attendance_records = ETGStaffAttendance.objects.select_related("staff_member").all()[:100]
        leave_requests = ETGStaffLeaveRequest.objects.select_related("staff_member", "reviewed_by").all()[:100]
    else:
        attendance_records = ETGStaffAttendance.objects.filter(
            staff_member=request.user
        ).order_by("-work_date")[:30]
        leave_requests = ETGStaffLeaveRequest.objects.filter(
            staff_member=request.user
        ).select_related("reviewed_by")[:30]
    today_attendance = ETGStaffAttendance.objects.filter(
        staff_member=request.user, work_date=today
    ).first()
    return render(request, "users/etg_staff_people_centre.html", {
        "today": today,
        "today_attendance": today_attendance,
        "attendance_records": attendance_records,
        "leave_requests": leave_requests,
        "can_review_leave": request.user.is_superuser,
    })



@login_required(login_url="/etg/login/")
def etg_staff_performance_reports(request):
    """Owner-only factual operational reports; no opaque employee scoring."""
    from datetime import timedelta
    from django.core.exceptions import PermissionDenied
    from django.db.models import Count, Q
    from django.utils import timezone
    from .models import ETGStaffTask, ETGStaffAttendance, ETGStaffLeaveRequest
    from .access_control import DIVISIONS

    if not request.user.is_superuser:
        raise PermissionDenied

    today = timezone.localdate()
    raw_start = (request.GET.get("start") or "").strip()
    raw_end = (request.GET.get("end") or "").strip()
    try:
        end_date = timezone.datetime.strptime(raw_end, "%Y-%m-%d").date() if raw_end else today
        start_date = timezone.datetime.strptime(raw_start, "%Y-%m-%d").date() if raw_start else end_date - timedelta(days=29)
    except ValueError:
        start_date, end_date = today - timedelta(days=29), today
        django_messages.error(request, "Invalid report dates. Showing the latest 30 days.")
    if end_date < start_date or (end_date - start_date).days > 365:
        start_date, end_date = today - timedelta(days=29), today
        django_messages.error(request, "Choose a valid date range of up to 366 days.")

    staff = User.objects.filter(is_staff=True, is_active=True).select_related(
        "etg_account_profile"
    ).annotate(
        tasks_created=Count(
            "etg_tasks_assigned",
            filter=Q(etg_tasks_assigned__created_at__date__gte=start_date,
                     etg_tasks_assigned__created_at__date__lte=end_date),
            distinct=True,
        ),
        tasks_completed=Count(
            "etg_tasks_assigned",
            filter=Q(etg_tasks_assigned__completed_at__date__gte=start_date,
                     etg_tasks_assigned__completed_at__date__lte=end_date,
                     etg_tasks_assigned__status=ETGStaffTask.Status.COMPLETED),
            distinct=True,
        ),
        attendance_days=Count(
            "etg_attendance_records",
            filter=Q(etg_attendance_records__work_date__gte=start_date,
                     etg_attendance_records__work_date__lte=end_date),
            distinct=True,
        ),
        pending_leave=Count(
            "etg_leave_requests",
            filter=Q(etg_leave_requests__status=ETGStaffLeaveRequest.Status.PENDING),
            distinct=True,
        ),
    ).order_by("username")

    division_rows = []
    for slug, label in DIVISIONS:
        division_tasks = ETGStaffTask.objects.filter(
            division=slug, created_at__date__gte=start_date,
            created_at__date__lte=end_date,
        )
        division_rows.append({
            "slug": slug,
            "label": label,
            "staff_count": sum(1 for member in staff if getattr(getattr(member, "etg_account_profile", None), "division", "") == slug),
            "tasks_created": division_tasks.count(),
            "tasks_completed": division_tasks.filter(
                status=ETGStaffTask.Status.COMPLETED,
                completed_at__date__gte=start_date,
                completed_at__date__lte=end_date,
            ).count(),
            "open_tasks": ETGStaffTask.objects.filter(
                division=slug,
            ).exclude(status__in=(ETGStaffTask.Status.COMPLETED, ETGStaffTask.Status.CANCELLED)).count(),
        })

    context = {
        "start_date": start_date,
        "end_date": end_date,
        "staff_rows": staff,
        "division_rows": division_rows,
        "total_staff": staff.count(),
        "total_tasks_created": ETGStaffTask.objects.filter(
            created_at__date__gte=start_date, created_at__date__lte=end_date
        ).count(),
        "total_tasks_completed": ETGStaffTask.objects.filter(
            status=ETGStaffTask.Status.COMPLETED,
            completed_at__date__gte=start_date, completed_at__date__lte=end_date,
        ).count(),
        "total_attendance": ETGStaffAttendance.objects.filter(
            work_date__gte=start_date, work_date__lte=end_date
        ).count(),
        "pending_leave_count": ETGStaffLeaveRequest.objects.filter(
            status=ETGStaffLeaveRequest.Status.PENDING
        ).count(),
    }
    return render(request, "users/etg_staff_performance_reports.html", context)



@login_required(login_url="/etg/login/")
def etg_staff_task_centre(request):
    """Owner-managed ETG tasks; assigned staff may update only their own task status."""
    from django.core.exceptions import PermissionDenied, ValidationError
    from django.db import transaction
    from django.shortcuts import get_object_or_404
    from django.utils import timezone
    from .access_control import DIVISIONS, has_division_access
    from .models import ETGStaffTask, ETGStaffTaskEvent

    if not request.user.is_staff or not request.user.is_active:
        raise PermissionDenied

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "create":
            if not request.user.is_superuser:
                raise PermissionDenied
            title = (request.POST.get("title") or "").strip()
            description = (request.POST.get("description") or "").strip()
            division = (request.POST.get("division") or "").strip()
            assignee_id = (request.POST.get("assigned_to") or "").strip()
            priority = (request.POST.get("priority") or ETGStaffTask.Priority.NORMAL).strip()
            due_date_raw = (request.POST.get("due_date") or "").strip()
            valid_divisions = {slug for slug, _label in DIVISIONS}
            if not title or len(title) > 180 or len(description) > 3000 or division not in valid_divisions or priority not in ETGStaffTask.Priority.values:
                django_messages.error(request, "Check the task title, description, division and priority.")
                return redirect("etg_staff_task_centre")
            assignee = get_object_or_404(User, pk=assignee_id, is_staff=True, is_active=True)
            if not has_division_access(assignee, division, "staff"):
                django_messages.error(request, "The selected staff member does not have staff-level access to that division.")
                return redirect("etg_staff_task_centre")
            due_date = None
            if due_date_raw:
                try:
                    due_date = timezone.datetime.strptime(due_date_raw, "%Y-%m-%d").date()
                except ValueError:
                    django_messages.error(request, "Enter a valid due date.")
                    return redirect("etg_staff_task_centre")
            with transaction.atomic():
                task = ETGStaffTask.objects.create(
                    title=title, description=description, division=division,
                    assigned_to=assignee, created_by=request.user,
                    priority=priority, due_date=due_date,
                )
                ETGStaffTaskEvent.objects.create(
                    task=task, actor=request.user, action="created",
                    new_status=task.status, note="Task created and assigned.",
                )
            django_messages.success(request, f"Task assigned to {assignee.username}.")
            return redirect("etg_staff_task_centre")

        if action == "update_status":
            new_status = (request.POST.get("status") or "").strip()
            allowed_statuses = {
                ETGStaffTask.Status.TODO,
                ETGStaffTask.Status.IN_PROGRESS,
                ETGStaffTask.Status.BLOCKED,
                ETGStaffTask.Status.COMPLETED,
            }
            if new_status not in allowed_statuses:
                django_messages.error(request, "Choose a valid task progress status.")
                return redirect("etg_staff_task_centre")
            note = (request.POST.get("note") or "").strip()
            if len(note) > 1000:
                django_messages.error(request, "Progress note must be 1,000 characters or fewer.")
                return redirect("etg_staff_task_centre")
            with transaction.atomic():
                task = get_object_or_404(
                    ETGStaffTask.objects.select_for_update(), pk=request.POST.get("task_id")
                )
                if task.assigned_to_id != request.user.pk and not request.user.is_superuser:
                    raise PermissionDenied
                previous_status = task.status
                task.status = new_status
                task.completed_at = timezone.now() if new_status == ETGStaffTask.Status.COMPLETED else None
                task.save(update_fields=("status", "completed_at", "updated_at"))
                if previous_status != new_status or note:
                    ETGStaffTaskEvent.objects.create(
                        task=task, actor=request.user, action="status_updated",
                        previous_status=previous_status, new_status=new_status, note=note,
                    )
            django_messages.success(request, "Task progress updated.")
            return redirect("etg_staff_task_centre")

        django_messages.error(request, "Choose a valid task action.")
        return redirect("etg_staff_task_centre")

    if request.user.is_superuser:
        tasks = ETGStaffTask.objects.select_related("assigned_to", "created_by").all()
        staff_members = User.objects.filter(is_staff=True, is_active=True).order_by("username")
    else:
        tasks = ETGStaffTask.objects.filter(assigned_to=request.user).select_related("assigned_to", "created_by")
        staff_members = User.objects.none()
    tasks = tasks.order_by("due_date", "-created_at", "-pk")[:200]
    task_ids = [task.pk for task in tasks]
    events = ETGStaffTaskEvent.objects.filter(task_id__in=task_ids).select_related("actor", "task").order_by("-occurred_at")[:100]
    return render(request, "users/etg_staff_task_centre.html", {
        "tasks": tasks,
        "staff_members": staff_members,
        "divisions": DIVISIONS,
        "events": events,
        "status_choices": ETGStaffTask.Status.choices,
        "priority_choices": ETGStaffTask.Priority.choices,
        "can_assign_tasks": request.user.is_superuser,
    })


@login_required
@require_POST
def etg_staff_offboard(request, user_id):
    """Reversibly remove ETG staff access without deleting the marketplace account."""
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.contrib.auth.models import Group
    from django.contrib.contenttypes.models import ContentType
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.shortcuts import get_object_or_404

    if not request.user.is_superuser:
        raise PermissionDenied

    if str(request.POST.get("confirmation", "")).strip() != "OFFBOARD":
        django_messages.error(request, "Type OFFBOARD exactly to confirm this access change.")
        return redirect("etg_access_control_centre")

    with transaction.atomic():
        target = get_object_or_404(
            User.objects.select_for_update(),
            pk=user_id, is_staff=True, is_active=True,
        )
        if target.pk == request.user.pk:
            django_messages.error(request, "You cannot offboard your own group-owner account.")
            return redirect("etg_access_control_centre")
        if target.is_superuser:
            django_messages.error(request, "A superuser cannot be offboarded through the staff workflow.")
            return redirect("etg_access_control_centre")

        removed_group_names = list(
            target.groups.filter(name__startswith="ETG:").order_by("name")
            .values_list("name", flat=True)
        )
        target.groups.remove(*Group.objects.filter(name__in=removed_group_names))
        target.is_staff = False
        target.save(update_fields=("is_staff",))
        LogEntry.objects.log_action(
            user_id=request.user.pk,
            content_type_id=ContentType.objects.get_for_model(User).pk,
            object_id=str(target.pk),
            object_repr=str(target)[:200],
            action_flag=CHANGE,
            change_message=(
                f"ETG staff access offboarded for user_id={target.pk}; "
                f"ETG groups removed={', '.join(removed_group_names) or 'none'}; "
                "marketplace account and data retained."
            ),
        )

    django_messages.success(
        request,
        f"ETG staff access removed for {target.username}. Their marketplace account and records were retained.",
    )
    return redirect("etg_access_control_centre")


@login_required
@require_POST
def etg_staff_profile_update(request, user_id):
    """Owner-only edit of non-security ETG profile fields; account access is untouched."""
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.contrib.contenttypes.models import ContentType
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.shortcuts import get_object_or_404
    from .access_control import DIVISIONS
    from .models import ETGAccountProfile

    if not request.user.is_superuser:
        raise PermissionDenied

    target = get_object_or_404(User, pk=user_id, is_staff=True, is_active=True)
    display_name = request.POST.get("display_name", "").strip()
    job_title = request.POST.get("job_title", "").strip()
    division = request.POST.get("division", "").strip()
    bio = request.POST.get("bio", "").strip()
    valid_divisions = {slug for slug, _label in DIVISIONS}
    if (
        len(display_name) > 120 or len(job_title) > 120 or len(bio) > 500
        or (division and division not in valid_divisions)
    ):
        django_messages.error(request, "Check the profile fields and choose a valid ETG division.")
        return redirect("etg_access_control_centre")

    with transaction.atomic():
        profile, _created = ETGAccountProfile.objects.select_for_update().get_or_create(user=target)
        before = {
            "display_name": profile.display_name,
            "job_title": profile.job_title,
            "division": profile.division,
            "bio": profile.bio,
        }
        profile.display_name = display_name
        profile.job_title = job_title
        profile.division = division
        profile.bio = bio
        profile.save(update_fields=("display_name", "job_title", "division", "bio", "updated_at"))
        after = {
            "display_name": profile.display_name,
            "job_title": profile.job_title,
            "division": profile.division,
            "bio": profile.bio,
        }
        if before != after:
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(ETGAccountProfile).pk,
                object_id=str(profile.pk),
                object_repr=str(profile)[:200],
                action_flag=CHANGE,
                change_message=f"ETG staff profile updated for user_id={target.pk}; fields={', '.join(k for k in after if before[k] != after[k])}.",
            )
    django_messages.success(request, f"ETG profile updated for {target.username}. Account permissions and marketplace details were not changed.")
    return redirect("etg_access_control_centre")



@login_required(login_url="/etg/login/")
def etg_strategic_objectives(request):
    """Owner-managed division objectives; assigned staff can report their own progress."""
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.shortcuts import get_object_or_404
    from django.utils import timezone
    from .access_control import DIVISIONS, has_division_access
    from .models import ETGStrategicObjective, ETGStrategicObjectiveEvent

    if not request.user.is_staff or not request.user.is_active:
        raise PermissionDenied

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "create":
            if not request.user.is_superuser:
                raise PermissionDenied
            title = (request.POST.get("title") or "").strip()
            description = (request.POST.get("description") or "").strip()
            division = (request.POST.get("division") or "").strip()
            owner_id = (request.POST.get("owner") or "").strip()
            target_raw = (request.POST.get("target_date") or "").strip()
            valid_divisions = {slug for slug, _label in DIVISIONS}
            if not title or len(title) > 180 or len(description) > 3000 or division not in valid_divisions:
                django_messages.error(request, "Enter a valid objective title, description and division.")
                return redirect("etg_strategic_objectives")
            owner = get_object_or_404(User, pk=owner_id, is_staff=True, is_active=True)
            if not has_division_access(owner, division, "staff"):
                django_messages.error(request, "The selected objective owner needs staff-level access to that division.")
                return redirect("etg_strategic_objectives")
            target_date = None
            if target_raw:
                try:
                    target_date = timezone.datetime.strptime(target_raw, "%Y-%m-%d").date()
                except ValueError:
                    django_messages.error(request, "Enter a valid target date.")
                    return redirect("etg_strategic_objectives")
            with transaction.atomic():
                objective = ETGStrategicObjective.objects.create(
                    title=title, description=description, division=division,
                    owner=owner, created_by=request.user, target_date=target_date,
                )
                ETGStrategicObjectiveEvent.objects.create(
                    objective=objective, actor=request.user, action="created",
                    new_progress=0, note="Strategic objective created.",
                )
            django_messages.success(request, "Strategic objective created and assigned.")
            return redirect("etg_strategic_objectives")

        if action == "update_progress":
            note = (request.POST.get("note") or "").strip()
            try:
                progress = int(request.POST.get("progress", ""))
            except (TypeError, ValueError):
                progress = -1
            if progress < 0 or progress > 100 or len(note) > 1000:
                django_messages.error(request, "Progress must be between 0 and 100; notes are limited to 1,000 characters.")
                return redirect("etg_strategic_objectives")
            with transaction.atomic():
                objective = get_object_or_404(
                    ETGStrategicObjective.objects.select_for_update(),
                    pk=request.POST.get("objective_id"),
                )
                if objective.owner_id != request.user.pk or not has_division_access(
                    request.user, objective.division, "staff"
                ):
                    raise PermissionDenied
                if progress == 100 and not request.user.is_superuser:
                    django_messages.error(request, "Only the group owner can formally mark an objective 100% complete.")
                    return redirect("etg_strategic_objectives")
                previous = objective.progress_percent
                if request.user.is_superuser:
                    status_value = (request.POST.get("status") or objective.status).strip()
                    if status_value not in ETGStrategicObjective.Status.values:
                        django_messages.error(request, "Choose a valid objective status.")
                        return redirect("etg_strategic_objectives")
                    objective.status = status_value
                else:
                    objective.status = (
                        ETGStrategicObjective.Status.AT_RISK
                        if request.POST.get("status") == "at_risk"
                        else ETGStrategicObjective.Status.ACTIVE
                    )
                objective.progress_percent = progress
                if objective.status == ETGStrategicObjective.Status.COMPLETED and progress != 100:
                    django_messages.error(request, "A completed objective must have 100% progress.")
                    return redirect("etg_strategic_objectives")
                objective.save(update_fields=("progress_percent", "status", "updated_at"))
                if previous != progress or note or request.POST.get("status"):
                    ETGStrategicObjectiveEvent.objects.create(
                        objective=objective, actor=request.user, action="progress_updated",
                        previous_progress=previous, new_progress=progress, note=note,
                    )
            django_messages.success(request, "Objective progress updated.")
            return redirect("etg_strategic_objectives")

        django_messages.error(request, "Choose a valid objective action.")
        return redirect("etg_strategic_objectives")

    if request.user.is_superuser:
        objectives = ETGStrategicObjective.objects.select_related("owner", "created_by").all()
        staff_members = User.objects.filter(is_staff=True, is_active=True).order_by("username")
    else:
        objectives = ETGStrategicObjective.objects.filter(
            owner=request.user
        ).select_related("owner", "created_by")
        staff_members = User.objects.none()
    objectives = objectives.order_by("target_date", "-updated_at", "-pk")[:200]
    objective_ids = [item.pk for item in objectives]
    events = ETGStrategicObjectiveEvent.objects.filter(
        objective_id__in=objective_ids
    ).select_related("actor", "objective").order_by("-occurred_at")[:100]
    return render(request, "users/etg_strategic_objectives.html", {
        "objectives": objectives,
        "staff_members": staff_members,
        "divisions": DIVISIONS,
        "status_choices": ETGStrategicObjective.Status.choices,
        "events": events,
        "can_create_objectives": request.user.is_superuser,
    })
