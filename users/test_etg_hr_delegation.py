from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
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
