"""Owner-controlled ETG staff appointments and append-only access audit."""
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .access_control import HR_ADMIN_GROUP, division_group_name
from .models import ETGAccessControlEvent, User


def _require_group_owner(actor):
    if not (
        getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and getattr(actor, "is_superuser", False)
    ):
        raise PermissionDenied("Only the active ETG Group Owner may appoint or revoke ETG authority.")


def _active_staff_target(target_user_id):
    try:
        return User.objects.select_for_update().get(
            pk=target_user_id, is_staff=True, is_active=True, is_superuser=False
        )
    except (User.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Choose an active, non-owner ETG staff account.")


@transaction.atomic
def set_hr_administrator(*, actor, target_user_id, enabled):
    _require_group_owner(actor)
    if not isinstance(enabled, bool):
        raise ValidationError("A valid appointment action is required.")
    target = _active_staff_target(target_user_id)
    group, _created = Group.objects.get_or_create(name=HR_ADMIN_GROUP)
    already_enabled = target.groups.filter(pk=group.pk).exists()
    if already_enabled == enabled:
        return target, False
    if enabled:
        target.groups.add(group)
        action = ETGAccessControlEvent.Action.HR_GRANTED
    else:
        target.groups.remove(group)
        action = ETGAccessControlEvent.Action.HR_REVOKED
    ETGAccessControlEvent.objects.create(actor=actor, target=target, action=action)
    return target, True


@transaction.atomic
def set_division_access(*, actor, target_user_id, division, role, enabled):
    _require_group_owner(actor)
    if not isinstance(enabled, bool):
        raise ValidationError("A valid access action is required.")
    try:
        group_name = division_group_name(division, role)
    except ValueError as exc:
        raise ValidationError("Choose a valid ETG division and role.") from exc
    target = _active_staff_target(target_user_id)
    group, _created = Group.objects.get_or_create(name=group_name)
    already_enabled = target.groups.filter(pk=group.pk).exists()
    if already_enabled == enabled:
        return target, False
    if enabled:
        target.groups.add(group)
        action = ETGAccessControlEvent.Action.DIVISION_GRANTED
    else:
        target.groups.remove(group)
        action = ETGAccessControlEvent.Action.DIVISION_REVOKED
    ETGAccessControlEvent.objects.create(
        actor=actor, target=target, action=action, division=division, role=role
    )
    return target, True


@transaction.atomic
def appoint_product_owner(*, actor, product_slug, target_user_id, note=""):
    """Appoint an active ETG staff member; only the Group Owner may decide."""
    _require_group_owner(actor)
    from .models import ETGProductOwnerAppointment
    from storefront.etg_products import ETG_PRODUCTS

    allowed_slugs = {item["slug"] for item in ETG_PRODUCTS}
    slug = str(product_slug or "").strip()
    if slug not in allowed_slugs:
        raise ValidationError("Choose a product in the ETG product register.")
    target = _active_staff_target(target_user_id)
    note = str(note or "").strip()[:500]

    current = ETGProductOwnerAppointment.objects.select_for_update().filter(
        product_slug=slug, is_active=True
    ).first()
    if current and current.owner_id == target.pk:
        return current, False

    if current:
        from django.utils import timezone
        current.is_active = False
        current.revoked_at = timezone.now()
        current.revoked_by = actor
        current.save(update_fields=("is_active", "revoked_at", "revoked_by"))
        ETGAccessControlEvent.objects.create(
            actor=actor, target=current.owner,
            action=ETGAccessControlEvent.Action.PRODUCT_OWNER_REVOKED,
            role="product_owner", note=f"Replaced on {slug}"[:500],
        )

    appointment = ETGProductOwnerAppointment.objects.create(
        product_slug=slug, owner=target, appointed_by=actor, note=note
    )
    ETGAccessControlEvent.objects.create(
        actor=actor, target=target,
        action=ETGAccessControlEvent.Action.PRODUCT_OWNER_GRANTED,
        role="product_owner", note=f"Appointed to {slug}" + (f": {note}" if note else ""),
    )
    return appointment, True


@transaction.atomic
def revoke_product_owner(*, actor, product_slug, note=""):
    """Revoke the current appointment without deleting its historical record."""
    _require_group_owner(actor)
    from django.utils import timezone
    from .models import ETGProductOwnerAppointment

    slug = str(product_slug or "").strip()
    current = ETGProductOwnerAppointment.objects.select_for_update().filter(
        product_slug=slug, is_active=True
    ).first()
    if not current:
        raise ValidationError("There is no active product owner appointment to revoke.")
    current.is_active = False
    current.revoked_at = timezone.now()
    current.revoked_by = actor
    current.save(update_fields=("is_active", "revoked_at", "revoked_by"))
    ETGAccessControlEvent.objects.create(
        actor=actor, target=current.owner,
        action=ETGAccessControlEvent.Action.PRODUCT_OWNER_REVOKED,
        role="product_owner",
        note=(f"Removed from {slug}: {str(note or '').strip()}"[:500]),
    )
    return current
