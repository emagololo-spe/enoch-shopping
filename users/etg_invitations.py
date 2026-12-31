"""Secure owner-issued ETG staff invitation operations."""
import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from .access_control import DIVISION_SLUGS, DIVISION_ROLES, HR_ADMIN_GROUP, division_group_name
from .models import ETGStaffInvitation, ETGStaffInvitationEvent, ETGAccountProfile


DEFAULT_INVITATION_HOURS = 72


def _is_group_owner(actor):
    return (
        getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_superuser", False)
    )


def _is_hr_admin(actor):
    return (
        getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_staff", False)
        and actor.groups.filter(name=HR_ADMIN_GROUP).exists()
    )


def _can_manage_invitations(actor):
    return _is_group_owner(actor) or _is_hr_admin(actor)


def _token_digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@transaction.atomic
def issue_staff_invitation(*, owner, email, division, role, lifetime_hours=DEFAULT_INVITATION_HOURS):
    """Create an invitation and return its raw token exactly once to the caller."""
    if not _can_manage_invitations(owner):
        raise PermissionError("Only the ETG group owner or an authorized HR administrator can issue staff invitations.")
    if not isinstance(email, str):
        raise ValidationError({"email": "Enter a valid email address."})
    normalized_email = email.strip().casefold()
    if not normalized_email:
        raise ValidationError({"email": "Enter an email address."})
    validate_email(normalized_email)
    if (
        not isinstance(division, str)
        or not isinstance(role, str)
        or division not in DIVISION_SLUGS
        or role not in DIVISION_ROLES
    ):
        raise ValidationError("Choose a valid ETG division and role.")
    # HR may recruit only ordinary staff/viewers. Division supervisors and
    # owners are appointed directly by the Group Owner, never by HR invitations.
    if _is_hr_admin(owner) and not _is_group_owner(owner) and role not in {"staff", "viewer"}:
        raise PermissionError("HR invitations are limited to staff and viewer access. The Group Owner appoints supervisors and division owners.")
    if isinstance(lifetime_hours, bool) or not isinstance(lifetime_hours, int) or not 1 <= lifetime_hours <= 168:
        raise ValidationError("Invitation lifetime must be between 1 and 168 hours.")

    raw_token = secrets.token_urlsafe(32)
    invitation = ETGStaffInvitation.objects.create(
        email=normalized_email,
        token_hash=_token_digest(raw_token),
        division=division,
        role=role,
        invited_by=owner,
        expires_at=timezone.now() + timedelta(hours=lifetime_hours),
    )
    ETGStaffInvitationEvent.objects.create(
        invitation=invitation, actor=owner, action="issued",
        note=f"Division={division}; role={role}; expiry_hours={lifetime_hours}",
    )
    return invitation, raw_token


@transaction.atomic
def revoke_staff_invitation(*, owner, invitation_id):
    if not _can_manage_invitations(owner):
        raise PermissionError("Only the ETG group owner or an authorized HR administrator can revoke staff invitations.")
    invitation = ETGStaffInvitation.objects.select_for_update().get(pk=invitation_id)
    if _is_hr_admin(owner) and not _is_group_owner(owner):
        if invitation.invited_by_id != owner.pk or invitation.role not in {"staff", "viewer"}:
            raise PermissionError("HR may revoke only its own pending staff/viewer invitations.")
    if not invitation.is_pending:
        raise ValidationError("Only pending invitations can be revoked.")
    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=("revoked_at",))
    ETGStaffInvitationEvent.objects.create(
        invitation=invitation, actor=owner, action="revoked",
    )
    return invitation


@transaction.atomic
def accept_staff_invitation(*, user, token):
    """Accept for the already-authenticated, email-verified account only."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        raise ValidationError("Sign in to the account that matches this invitation.")
    if not getattr(user, "email_verified", False):
        raise ValidationError("Verify your email address before accepting an ETG invitation.")
    normalized_email = (getattr(user, "email", "") or "").strip().casefold()
    if (
        not normalized_email
        or not isinstance(token, str)
        or not token
        or len(token) > 128
    ):
        raise ValidationError("The invitation is invalid, expired, used or revoked.")

    digest = _token_digest(token)
    try:
        invitation = ETGStaffInvitation.objects.select_for_update().get(token_hash=digest)
    except ETGStaffInvitation.DoesNotExist:
        raise ValidationError("The invitation is invalid, expired, used or revoked.")

    now = timezone.now()
    if (
        invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= now
        or invitation.email != normalized_email
    ):
        raise ValidationError("The invitation is invalid, expired, used or revoked.")

    # Never elevate an account that has become a superuser through another path.
    if user.is_superuser:
        raise ValidationError("This account already has group-owner privileges.")
    invitation.accepted_at = now
    invitation.accepted_by = user
    invitation.save(update_fields=("accepted_at", "accepted_by"))
    user.is_staff = True
    user.save(update_fields=("is_staff",))
    group_name = division_group_name(invitation.division, invitation.role)
    group, _created = Group.objects.get_or_create(name=group_name)
    user.groups.add(group)
    profile, _created = ETGAccountProfile.objects.get_or_create(user=user)
    profile.division = invitation.division
    profile.job_title = invitation.role.title()
    profile.save(update_fields=("division", "job_title", "updated_at"))
    ETGStaffInvitationEvent.objects.create(
        invitation=invitation, actor=user, action="accepted",
        note=f"Staff access activated for user_id={user.pk}",
    )
    return invitation

INVITATION_ATTEMPT_LIMIT = 10
INVITATION_ATTEMPT_WINDOW = timedelta(minutes=15)


def record_invitation_attempt(*, remote_addr):
    """Record a token submission and return False once the IP exceeds its window limit.

    Only an HMAC digest of the network address is persisted; raw IP addresses are
    never stored in the invitation-attempt table. REMOTE_ADDR must be supplied by
    the web server, not copied from an untrusted forwarded header.
    """
    import hmac
    from django.conf import settings
    from .models import ETGInvitationAttempt

    address = (remote_addr or "unknown").strip()[:128]
    digest = hmac.new(
        settings.SECRET_KEY.encode("utf-8"), address.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    now = timezone.now()
    cutoff = now - INVITATION_ATTEMPT_WINDOW
    ETGInvitationAttempt.objects.filter(occurred_at__lt=now - timedelta(days=1)).delete()
    recent_count = ETGInvitationAttempt.objects.filter(
        remote_hash=digest, occurred_at__gte=cutoff
    ).count()
    ETGInvitationAttempt.objects.create(remote_hash=digest)
    return recent_count < INVITATION_ATTEMPT_LIMIT
