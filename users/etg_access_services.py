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
