from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from .access_control import HR_ADMIN_GROUP
from .etg_invitations import issue_staff_invitation, revoke_staff_invitation
from .models import ETGStaffInvitation


User = get_user_model()


class ETGDelegatedHRInvitationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="hr-group-owner", email="hr-owner@example.test",
            password="Strong-test-password-123",
        )
        self.hr = User.objects.create_user(
            username="hr-manager", email="hr-manager@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.hr.groups.add(Group.objects.create(name=HR_ADMIN_GROUP))
        self.staff = User.objects.create_user(
            username="ordinary-hr-staff", email="ordinary@example.test",
            password="Strong-test-password-123", is_staff=True,
        )

    def test_delegated_hr_can_issue_and_revoke_invitation(self):
        invitation, token = issue_staff_invitation(
            owner=self.hr, email="new.employee@example.test",
            division="finance", role="staff",
        )
        self.assertTrue(token)
        self.assertEqual(invitation.invited_by, self.hr)
        revoked = revoke_staff_invitation(owner=self.hr, invitation_id=invitation.pk)
        self.assertIsNotNone(revoked.revoked_at)
        self.assertEqual(invitation.events.count(), 2)

    def test_ordinary_staff_cannot_issue_or_revoke_invitations(self):
        with self.assertRaises(PermissionError):
            issue_staff_invitation(
                owner=self.staff, email="new.employee@example.test",
                division="finance", role="staff",
            )
        invitation, _token = issue_staff_invitation(
            owner=self.owner, email="another.employee@example.test",
            division="finance", role="staff",
        )
        with self.assertRaises(PermissionError):
            revoke_staff_invitation(owner=self.staff, invitation_id=invitation.pk)
        self.assertTrue(ETGStaffInvitation.objects.filter(pk=invitation.pk, revoked_at__isnull=True).exists())

    def test_inactive_hr_cannot_issue_invitations(self):
        self.hr.is_active = False
        self.hr.save(update_fields=("is_active",))
        with self.assertRaises(PermissionError):
            issue_staff_invitation(
                owner=self.hr, email="new.employee@example.test",
                division="finance", role="staff",
            )

    def test_owner_retains_invitation_authority(self):
        invitation, _token = issue_staff_invitation(
            owner=self.owner, email="owner-issued@example.test",
            division="finance", role="supervisor",
        )
        self.assertEqual(invitation.invited_by, self.owner)

    def test_hr_cannot_grant_division_owner_or_supervisor_access(self):
        from django.test import Client
        from .access_control import division_group_name
        client = Client()
        client.force_login(self.hr)
        for role in ("supervisor", "owner"):
            response = client.post("/business-os/access-control/", {
                "action": "grant", "user_id": self.staff.pk,
                "division": "finance", "role": role,
            })
            self.assertEqual(response.status_code, 403)
            self.assertFalse(
                self.staff.groups.filter(name=division_group_name("finance", role)).exists()
            )

    def test_hr_cannot_appoint_another_hr_administrator(self):
        from django.test import Client
        client = Client()
        client.force_login(self.hr)
        response = client.post("/business-os/access-control/", {
            "action": "grant_hr_admin", "user_id": self.staff.pk,
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.staff.groups.filter(name=HR_ADMIN_GROUP).exists())

    def test_hr_sees_only_its_own_pending_invitations(self):
        issue_staff_invitation(
            owner=self.owner, email="owner-private@example.test",
            division="finance", role="staff",
        )
        issue_staff_invitation(
            owner=self.hr, email="hr-owned@example.test",
            division="finance", role="staff",
        )
        from django.test import Client
        client = Client()
        client.force_login(self.hr)
        response = client.get("/business-os/access-control/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "hr-owned@example.test")
        self.assertNotContains(response, "owner-private@example.test")
        self.assertNotContains(response, "ordinary-hr-staff")
        self.assertNotContains(response, "Assign or revoke division access")


class ETGAccessControlAuditTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="audit-owner", email="audit-owner@example.test",
            password="Strong-test-password-123",
        )
        self.other_owner = User.objects.create_superuser(
            username="audit-other-owner", email="audit-other-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="audit-staff", email="audit-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )

    def test_owner_appointments_create_append_only_events(self):
        from .etg_access_services import set_hr_administrator, set_division_access
        from .models import ETGAccessControlEvent
        _target, changed = set_hr_administrator(
            actor=self.owner, target_user_id=self.staff.pk, enabled=True
        )
        self.assertTrue(changed)
        _target, changed = set_division_access(
            actor=self.owner, target_user_id=self.staff.pk,
            division="finance", role="supervisor", enabled=True,
        )
        self.assertTrue(changed)
        events = list(ETGAccessControlEvent.objects.order_by("pk"))
        self.assertEqual([event.action for event in events], [
            ETGAccessControlEvent.Action.HR_GRANTED,
            ETGAccessControlEvent.Action.DIVISION_GRANTED,
        ])
        self.assertEqual(events[1].division, "finance")
        self.assertEqual(events[1].role, "supervisor")
        with self.assertRaises(ValidationError):
            events[0].save()
        with self.assertRaises(ValidationError):
            events[0].delete()

    def test_repeated_same_access_request_does_not_create_duplicate_audit_event(self):
        from .etg_access_services import set_division_access
        from .models import ETGAccessControlEvent
        set_division_access(
            actor=self.owner, target_user_id=self.staff.pk,
            division="finance", role="staff", enabled=True,
        )
        _target, changed = set_division_access(
            actor=self.owner, target_user_id=self.staff.pk,
            division="finance", role="staff", enabled=True,
        )
        self.assertFalse(changed)
        self.assertEqual(ETGAccessControlEvent.objects.count(), 1)

    def test_non_owner_cannot_change_access_or_create_audit_event(self):
        from .etg_access_services import set_division_access, set_hr_administrator
        from .models import ETGAccessControlEvent
        operations = (
            lambda: set_division_access(
                actor=self.staff, target_user_id=self.staff.pk,
                division="finance", role="staff", enabled=True,
            ),
            lambda: set_hr_administrator(
                actor=self.staff, target_user_id=self.staff.pk, enabled=True,
            ),
        )
        for operation in operations:
            with self.assertRaises(PermissionDenied):
                operation()
        self.assertEqual(ETGAccessControlEvent.objects.count(), 0)

    def test_group_owner_can_view_append_only_access_audit(self):
        from .etg_access_services import set_hr_administrator
        set_hr_administrator(
            actor=self.owner, target_user_id=self.staff.pk, enabled=True,
        )
        from django.test import Client
        client = Client()
        client.force_login(self.owner)
        response = client.get("/business-os/access-control/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Append-only access and appointment audit")
        self.assertContains(response, "HR administrator appointed")
        self.assertContains(response, self.staff.username)

    def test_hr_cannot_view_group_access_audit(self):
        from django.contrib.auth.models import Group
        from .access_control import HR_ADMIN_GROUP
        from .etg_access_services import set_hr_administrator
        set_hr_administrator(
            actor=self.owner, target_user_id=self.staff.pk, enabled=True,
        )
        hr = User.objects.create_user(
            username="audit-view-hr", email="audit-view-hr@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        hr.groups.add(Group.objects.get(name=HR_ADMIN_GROUP))
        from django.test import Client
        client = Client()
        client.force_login(hr)
        response = client.get("/business-os/access-control/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Append-only access and appointment audit")

    def test_superuser_cannot_be_appointed_as_hr_administrator(self):
        from .etg_access_services import set_hr_administrator
        with self.assertRaises(ValidationError):
            set_hr_administrator(
                actor=self.owner, target_user_id=self.other_owner.pk, enabled=True,
            )
