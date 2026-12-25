import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from users.models import OneTimeCode
from users.verification import deliver_code

from .models import ShipmentVerificationChallenge


def _digest(value):
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        str(value).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def issue_shipment_challenge(*, shipment, purpose, actor):
    now = timezone.now()
    recent = ShipmentVerificationChallenge.objects.filter(
        shipment=shipment, purpose=purpose, created_at__gte=now - timedelta(hours=1)
    ).count()
    if recent >= 5:
        raise ValueError("Too many shipment verification codes requested. Try again later.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    customer = shipment.order.user
    deliver_code(
        user=customer, channel=OneTimeCode.Channel.EMAIL,
        destination=customer.email, code=code,
    )
    ShipmentVerificationChallenge.objects.filter(
        shipment=shipment, purpose=purpose, consumed_at__isnull=True
    ).update(consumed_at=now)
    return ShipmentVerificationChallenge.objects.create(
        shipment=shipment, purpose=purpose, code_hash=_digest(code),
        destination_hint=(customer.email[:2] + "***" + customer.email[customer.email.find("@"):])[:160],
        issued_by=actor, expires_at=now + timedelta(minutes=5),
    )


def consume_shipment_challenge(*, challenge, code):
    if challenge.consumed_at or challenge.expires_at <= timezone.now() or challenge.attempts >= 5:
        return False
    challenge.attempts += 1
    if not hmac.compare_digest(challenge.code_hash, _digest(code)):
        challenge.save(update_fields=["attempts"])
        return False
    challenge.consumed_at = timezone.now()
    challenge.save(update_fields=["attempts", "consumed_at"])
    return True
