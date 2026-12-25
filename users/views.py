from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from .serializers import UserSerializer

User = get_user_model()


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("-date_joined")
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    # Account creation is handled by the dedicated registration endpoint.
    # Users may only view/update their own profile; staff may list users.
    http_method_names = ["get", "put", "patch", "head", "options"]

    def get_queryset(self):
        if self.request.user.is_staff:
            return User.objects.all().order_by("-date_joined")
        return User.objects.filter(pk=self.request.user.pk)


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
def register(request):
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    name = (request.data.get("name") or "").strip()
    if not email or not password:
        return Response({"detail": "Email and password are required."}, status=400)
    if len(password) < 8:
        return Response({"detail": "Password must be at least 8 characters."}, status=400)
    if User.objects.filter(email=email).exists():
        return Response({"detail": "An account with that email already exists."}, status=400)
    user = User.objects.create_user(
        username=_username_for(email, name),
        email=email,
        password=password,
        first_name=name,
        role=User.Role.CUSTOMER,
    )
    login(request, user)
    return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def login_view(request):
    identifier = (request.data.get("identifier") or request.data.get("email") or "").strip()
    password = request.data.get("password") or ""
    user = User.objects.filter(email=identifier.lower()).first() if "@" in identifier else None
    username = user.username if user else identifier
    authenticated = authenticate(request, username=username, password=password)
    if not authenticated:
        return Response({"detail": "Invalid email/username or password."}, status=400)
    login(request, authenticated)
    return Response(UserSerializer(authenticated).data)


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
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=429)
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
def verify_customer_qr(request):
    if not (request.user.is_staff or request.user.role == User.Role.SELLER):
        return Response({"detail": "Only authorised staff and seller accounts can scan customer QR credentials."}, status=403)
    from .verification import verify_qr_token
    payload = str(request.data.get("payload", ""))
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
def revoke_customer_qr(request):
    from django.utils import timezone
    from .models import CustomerVerificationCredential
    updated = CustomerVerificationCredential.objects.filter(
        user=request.user, revoked_at__isnull=True
    ).update(revoked_at=timezone.now())
    return Response({"ok": True, "revoked_credentials": updated})

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def customer_security_center(request):
    from .models import CustomerVerificationCredential
    active_credential = CustomerVerificationCredential.objects.filter(
        user=request.user, revoked_at__isnull=True,
        expires_at__gt=__import__("django.utils.timezone", fromlist=["now"]).now(),
    ).first()
    return render(request, "users/security_center.html", {
        "active_credential": active_credential,
        "email_verified": request.user.email_verified,
        "phone_verified": request.user.phone_verified,
    })
