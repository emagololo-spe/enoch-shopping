import base64
import hashlib
import hmac
import io
import secrets
from datetime import timedelta

import qrcode
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.module_loading import import_string
from django.db import transaction

from .models import CustomerVerificationCredential, OneTimeCode


def _digest(value):
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@transaction.atomic
def create_qr_credential(user):
    """Rotate the user's QR credential and return its QR image only once."""
    # Serialize concurrent rotations for this account so only one active QR remains.
    user.__class__.objects.select_for_update().get(pk=user.pk)
    now = timezone.now()
    CustomerVerificationCredential.objects.filter(
        user=user, revoked_at__isnull=True
    ).update(revoked_at=now)
    raw_token = secrets.token_urlsafe(32)
    credential = CustomerVerificationCredential.objects.create(
        user=user,
        token_hash=_digest(raw_token),
        token_hint=raw_token[-8:],
        expires_at=now + timedelta(days=365),
    )
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=7, border=3)
    qr.add_data("ETG-CUSTOMER-V1:" + raw_token)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    data_uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    return credential, data_uri


def deliver_code(*, user, channel, destination, code):
    if channel == OneTimeCode.Channel.EMAIL:
        if not settings.DEBUG and not getattr(settings, "EMAIL_HOST", ""):
            raise RuntimeError("Email delivery is not configured.")
        sent = send_mail(
            "Your ETG verification code",
            f"Your ETG verification code is {code}. It expires in 5 minutes. Do not share it with anyone.",
            getattr(settings, "DEFAULT_FROM_EMAIL", "security@etg.local"),
            [destination],
            fail_silently=False,
        )
        if not sent:
            raise RuntimeError("Email provider did not accept the message.")
        return
    backend_path = getattr(settings, "ETG_SMS_BACKEND", "")
    if not backend_path:
        raise RuntimeError("SMS delivery is not configured. Configure ETG_SMS_BACKEND before enabling SMS OTP.")
    backend = import_string(backend_path)
    backend(destination, f"Your ETG verification code is {code}. It expires in 5 minutes. Do not share it.")


@transaction.atomic
def issue_code(*, user, channel, purpose, destination):
    # Serialize per-account issuance so concurrent requests cannot bypass the cap.
    user.__class__.objects.select_for_update().get(pk=user.pk)
    now = timezone.now()
    recent = OneTimeCode.objects.filter(user=user, created_at__gte=now - timedelta(hours=1)).count()
    if recent >= 5:
        raise ValueError("Too many verification codes requested. Try again later.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    record = OneTimeCode.objects.create(
        user=user,
        channel=channel,
        purpose=purpose,
        destination=destination,
        code_hash=_digest(code),
        expires_at=now + timedelta(minutes=5),
    )
    try:
        deliver_code(user=user, channel=channel, destination=destination, code=code)
    except Exception:
        record.delete()
        raise
    return record


@transaction.atomic
def consume_code(*, user, code, purpose):
    # Serialize all code consumption for this account, then lock the selected
    # code row. This prevents concurrent confirmations from racing across two
    # outstanding codes for the same user.
    user.__class__.objects.select_for_update().get(pk=user.pk)
    now = timezone.now()
    record = OneTimeCode.objects.select_for_update().filter(
        user=user, purpose=purpose, consumed_at__isnull=True,
        expires_at__gt=now, attempts__lt=5,
    ).order_by("-created_at").first()
    if not record:
        return None
    record.attempts += 1
    if (
        not isinstance(code, str)
        or len(code) != 6
        or not code.isascii()
        or not code.isdigit()
        or not hmac.compare_digest(record.code_hash, _digest(code))
    ):
        record.save(update_fields=["attempts"])
        return None
    record.consumed_at = now
    record.save(update_fields=["attempts", "consumed_at"])
    return record


def verify_qr_token(raw_token):
    token = str(raw_token or "").strip()
    if not token or len(token) > 200:
        return None
    credential = CustomerVerificationCredential.objects.select_related("user").filter(
        token_hash=_digest(token), revoked_at__isnull=True, expires_at__gt=timezone.now(),
        user__is_active=True,
    ).first()
    if credential:
        credential.last_used_at = timezone.now()
        credential.save(update_fields=["last_used_at"])
    return credential
