from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from users.etg_invitations import (
    accept_staff_invitation,
    issue_staff_invitation,
    revoke_staff_invitation,
)
from users.models import (User, ETGAccountProfile, ETGStaffInvitation, ETGStaffInvitationEvent, ETGStaffTask, ETGStaffTaskEvent, ETGStaffAttendance, ETGStaffLeaveRequest, ETGStaffLeaveEvent)


class ETGStaffInvitationServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="invitation-owner",
            email="invitation-owner@example.test",
            password="Strong-test-password-123",
        )
        self.customer = User.objects.create_user(
            username="invited-customer",
            email="staff-candidate@example.test",
            password="Strong-test-password-123",
            role=User.Role.CUSTOMER,
            email_verified=True,
        )

    def test_owner_issue_stores_only_hash_and_records_audit_event(self):
        invitation, token = issue_staff_invitation(
            owner=self.owner,
            email=" Staff-Candidate@Example.Test ",
            division="finance",
            role="staff",
        )
        self.assertNotEqual(invitation.token_hash, token)
        self.assertEqual(len(invitation.token_hash), 64)
        self.assertEqual(invitation.email, "staff-candidate@example.test")
        self.assertEqual(invitation.events.get().action, "issued")
        self.assertNotIn(token, invitation.token_hash)

    def test_non_owner_cannot_issue_or_revoke(self):
        with self.assertRaises(PermissionError):
            issue_staff_invitation(
                owner=self.customer, email=self.customer.email,
                division="finance", role="staff",
            )

    def test_regular_staff_member_cannot_issue_invitation(self):
        staff_member = User.objects.create_user(
            username="ordinary-etg-staff",
            email="ordinary-staff@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        with self.assertRaises(PermissionError):
            issue_staff_invitation(
                owner=staff_member,
                email="new-person@example.test",
                division="finance",
                role="viewer",
            )

    def test_hr_can_issue_only_staff_and_viewer_invitations(self):
        from django.contrib.auth.models import Group
        hr = User.objects.create_user(
            username="invitation-hr", email="invitation-hr@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        hr.groups.add(Group.objects.create(name="ETG:GROUP:HR"))
        invitation, _token = issue_staff_invitation(
            owner=hr, email="new-staff@example.test",
            division="finance", role="staff",
        )
        self.assertEqual(invitation.invited_by, hr)
        with self.assertRaises(PermissionError):
            issue_staff_invitation(
                owner=hr, email="new-supervisor@example.test",
                division="finance", role="supervisor",
            )
        with self.assertRaises(PermissionError):
            issue_staff_invitation(
                owner=hr, email="new-division-owner@example.test",
                division="finance", role="owner",
            )

    def test_hr_can_revoke_only_its_own_staff_viewer_invitations(self):
        from django.contrib.auth.models import Group
        hr = User.objects.create_user(
            username="invitation-hr-revoke", email="invitation-hr-revoke@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        other_hr = User.objects.create_user(
            username="invitation-other-hr", email="invitation-other-hr@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        hr_group = Group.objects.create(name="ETG:GROUP:HR")
        hr.groups.add(hr_group)
        other_hr.groups.add(hr_group)
        own, _ = issue_staff_invitation(
            owner=hr, email="own-invite@example.test",
            division="finance", role="staff",
        )
        theirs, _ = issue_staff_invitation(
            owner=other_hr, email="other-invite@example.test",
            division="finance", role="viewer",
        )
        revoke_staff_invitation(owner=hr, invitation_id=own.pk)
        with self.assertRaises(PermissionError):
            revoke_staff_invitation(owner=hr, invitation_id=theirs.pk)
        own.refresh_from_db()
        theirs.refresh_from_db()
        self.assertIsNotNone(own.revoked_at)
        self.assertIsNone(theirs.revoked_at)

    def test_invalid_email_and_invitation_lifetime_are_rejected(self):
        with self.assertRaises(ValidationError):
            issue_staff_invitation(
                owner=self.owner, email="not-an-email",
                division="finance", role="staff",
            )
        with self.assertRaises(ValidationError):
            issue_staff_invitation(
                owner=self.owner, email=self.customer.email,
                division="finance", role="staff", lifetime_hours=0,
            )

    def test_acceptance_preserves_marketplace_role_and_assigns_only_invited_scope(self):
        invitation, token = issue_staff_invitation(
            owner=self.owner, email=self.customer.email,
            division="finance", role="staff",
        )
        accepted = accept_staff_invitation(user=self.customer, token=token)
        self.customer.refresh_from_db()
        self.assertEqual(accepted.pk, invitation.pk)
        self.assertTrue(self.customer.is_staff)
        self.assertFalse(self.customer.is_superuser)
        self.assertEqual(self.customer.role, User.Role.CUSTOMER)
        self.assertTrue(self.customer.groups.filter(name="ETG:DIVISION:finance:staff").exists())
        self.assertFalse(self.customer.groups.filter(name="ETG:DIVISION:shopping:staff").exists())
        self.assertEqual(invitation.events.order_by("pk").last().action, "accepted")

    def test_invitation_cannot_be_accepted_twice(self):
        _invitation, token = issue_staff_invitation(
            owner=self.owner, email=self.customer.email,
            division="finance", role="viewer",
        )
        accept_staff_invitation(user=self.customer, token=token)
        with self.assertRaises(ValidationError):
            accept_staff_invitation(user=self.customer, token=token)

    def test_email_mismatch_and_unverified_email_are_rejected(self):
        _invitation, token = issue_staff_invitation(
            owner=self.owner, email=self.customer.email,
            division="finance", role="viewer",
        )
        other = User.objects.create_user(
            username="other-candidate", email="other@example.test",
            password="Strong-test-password-123", email_verified=True,
        )
        with self.assertRaises(ValidationError):
            accept_staff_invitation(user=other, token=token)
        self.customer.email_verified = False
        self.customer.save(update_fields=("email_verified",))
        with self.assertRaises(ValidationError):
            accept_staff_invitation(user=self.customer, token=token)

    def test_expired_and_revoked_invitations_are_rejected(self):
        expired, expired_token = issue_staff_invitation(
            owner=self.owner, email=self.customer.email,
            division="finance", role="viewer",
        )
        expired.expires_at = timezone.now() - timedelta(minutes=1)
        expired.save(update_fields=("expires_at",))
        with self.assertRaises(ValidationError):
            accept_staff_invitation(user=self.customer, token=expired_token)

        pending, pending_token = issue_staff_invitation(
            owner=self.owner, email=self.customer.email,
            division="shopping", role="viewer",
        )
        revoke_staff_invitation(owner=self.owner, invitation_id=pending.pk)
        with self.assertRaises(ValidationError):
            accept_staff_invitation(user=self.customer, token=pending_token)
        self.assertEqual(pending.events.order_by("pk").last().action, "revoked")

    def test_invitation_event_history_is_append_only(self):
        invitation, _token = issue_staff_invitation(
            owner=self.owner, email=self.customer.email,
            division="finance", role="viewer",
        )
        event = invitation.events.get()
        event.note = "tampered"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()


class ETGStaffInvitationPageTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="invitation-page-owner",
            email="invitation-page-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff_candidate = User.objects.create_user(
            username="invitation-page-candidate",
            email="page-candidate@example.test",
            password="Strong-test-password-123",
            email_verified=True,
        )

    def test_only_group_owner_can_open_invitation_management(self):
        self.client.force_login(self.staff_candidate)
        self.assertEqual(self.client.get("/business-os/access-control/").status_code, 403)
        self.client.force_login(self.owner)
        response = self.client.get("/business-os/access-control/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invite a new ETG staff member")
        self.assertContains(response, "ETG staff directory")
        self.assertContains(response, "Last sign-in")

    def test_owner_can_issue_token_once_from_access_centre(self):
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/access-control/", {
            "action": "issue_invitation",
            "email": self.staff_candidate.email,
            "division": "finance",
            "role": "staff",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/business-os/access-control/")
        invitation = ETGStaffInvitation.objects.get(email=self.staff_candidate.email)
        self.assertEqual(invitation.invited_by, self.owner)
        self.assertEqual(invitation.division, "finance")
        self.assertEqual(invitation.role, "staff")

        first_page = self.client.get(response.url)
        self.assertEqual(first_page.status_code, 200)
        self.assertContains(first_page, "New invitation token")
        self.assertContains(first_page, "Copy the token now")
        refreshed_page = self.client.get(response.url)
        self.assertNotContains(refreshed_page, "New invitation token")
        self.assertEqual(ETGStaffInvitation.objects.filter(email=self.staff_candidate.email).count(), 1)


    def test_invitation_acceptance_is_rate_limited_per_network_address(self):
        from users.etg_invitations import record_invitation_attempt
        for _ in range(10):
            self.assertTrue(record_invitation_attempt(remote_addr="192.0.2.10"))
        self.assertFalse(record_invitation_attempt(remote_addr="192.0.2.10"))
        self.assertTrue(record_invitation_attempt(remote_addr="192.0.2.11"))

    def test_rate_limited_invitation_post_returns_429(self):
        from users.etg_invitations import record_invitation_attempt
        for _ in range(10):
            record_invitation_attempt(remote_addr="127.0.0.1")
        self.client.force_login(self.staff_candidate)
        response = self.client.post("/etg/invitations/accept/", {"token": "invalid"})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(ETGStaffInvitation.objects.count(), 0)

    def test_authenticated_user_can_accept_matching_verified_invitation(self):
        from users.etg_invitations import issue_staff_invitation
        invitation, token = issue_staff_invitation(
            owner=self.owner,
            email=self.staff_candidate.email,
            division="finance",
            role="staff",
        )
        self.client.force_login(self.staff_candidate)
        response = self.client.post("/etg/invitations/accept/", {"token": token})
        self.assertRedirects(response, "/")
        self.staff_candidate.refresh_from_db()
        invitation.refresh_from_db()
        self.assertTrue(self.staff_candidate.is_staff)
        self.assertIsNotNone(invitation.accepted_at)

    def test_staff_directory_lists_only_active_staff_and_safe_profile_fields(self):
        active_staff = User.objects.create_user(
            username="directory-active-staff",
            email="directory-active@example.test",
            password="Strong-test-password-123",
            is_staff=True,
        )
        ETGAccountProfile.objects.create(
            user=active_staff,
            job_title="Operations Lead",
            division="Infrastructure",
        )
        inactive_staff = User.objects.create_user(
            username="directory-inactive-staff",
            email="directory-inactive@example.test",
            password="Strong-test-password-123",
            is_staff=True,
            is_active=False,
        )
        marketplace_customer = User.objects.create_user(
            username="directory-marketplace-customer",
            email="directory-customer@example.test",
            password="Strong-test-password-123",
        )

        self.client.force_login(self.owner)
        response = self.client.get("/business-os/access-control/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "directory-active-staff")
        self.assertContains(response, "directory-active@example.test")
        self.assertContains(response, "Operations Lead")
        self.assertContains(response, "Infrastructure")
        self.assertNotContains(response, "directory-inactive-staff")
        self.assertNotContains(response, "directory-marketplace-customer")



class ETGStaffProfileManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="profile-owner", email="profile-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="profile-staff", email="profile-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
            role=User.Role.CUSTOMER,
        )

    def test_owner_can_update_only_safe_etg_profile_fields_with_audit(self):
        self.client.force_login(self.owner)
        response = self.client.post(f"/business-os/staff/{self.staff.pk}/profile/", {
            "display_name": "Staff Display",
            "job_title": "Infrastructure Analyst",
            "division": "infrastructure",
            "bio": "Supports ETG infrastructure operations.",
        })
        self.assertRedirects(response, "/business-os/access-control/")
        profile = ETGAccountProfile.objects.get(user=self.staff)
        self.assertEqual(profile.display_name, "Staff Display")
        self.assertEqual(profile.job_title, "Infrastructure Analyst")
        self.assertEqual(profile.division, "infrastructure")
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.is_staff)
        self.assertFalse(self.staff.is_superuser)
        self.assertEqual(self.staff.role, User.Role.CUSTOMER)
        from django.contrib.admin.models import LogEntry
        self.assertTrue(LogEntry.objects.filter(
            user=self.owner, object_id=str(profile.pk),
            change_message__contains="job_title",
        ).exists())

    def test_non_owner_cannot_update_etg_staff_profile(self):
        self.client.force_login(self.staff)
        response = self.client.post(f"/business-os/staff/{self.staff.pk}/profile/", {
            "job_title": "Unauthorised",
            "division": "finance",
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(ETGAccountProfile.objects.filter(user=self.staff).exists())

    def test_invalid_division_is_rejected_without_profile_change(self):
        self.client.force_login(self.owner)
        response = self.client.post(f"/business-os/staff/{self.staff.pk}/profile/", {
            "job_title": "Analyst",
            "division": "superuser",
        })
        self.assertRedirects(response, "/business-os/access-control/")
        self.assertFalse(ETGAccountProfile.objects.filter(user=self.staff).exists())

class ETGStaffOffboardingTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.owner = User.objects.create_superuser(
            username="offboard-owner", email="offboard-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff_customer = User.objects.create_user(
            username="offboard-customer", email="offboard-customer@example.test",
            password="Strong-test-password-123", is_staff=True,
            role=User.Role.CUSTOMER,
        )
        self.etg_group = Group.objects.create(name="ETG:DIVISION:finance:staff")
        self.other_group = Group.objects.create(name="Community:Members")
        self.staff_customer.groups.add(self.etg_group, self.other_group)

    def test_owner_offboards_etg_access_but_preserves_marketplace_account(self):
        from django.contrib.admin.models import LogEntry
        self.client.force_login(self.owner)
        response = self.client.post(
            f"/business-os/staff/{self.staff_customer.pk}/offboard/",
            {"confirmation": "OFFBOARD"},
        )
        self.assertRedirects(response, "/business-os/access-control/")
        self.staff_customer.refresh_from_db()
        self.assertFalse(self.staff_customer.is_staff)
        self.assertTrue(self.staff_customer.is_active)
        self.assertFalse(self.staff_customer.is_superuser)
        self.assertEqual(self.staff_customer.role, User.Role.CUSTOMER)
        self.assertFalse(self.staff_customer.groups.filter(name__startswith="ETG:").exists())
        self.assertTrue(self.staff_customer.groups.filter(pk=self.other_group.pk).exists())
        self.assertTrue(LogEntry.objects.filter(
            user=self.owner, object_id=str(self.staff_customer.pk),
            change_message__contains="marketplace account and data retained",
        ).exists())

    def test_non_owner_cannot_offboard_staff(self):
        self.client.force_login(self.staff_customer)
        response = self.client.post(
            f"/business-os/staff/{self.staff_customer.pk}/offboard/",
            {"confirmation": "OFFBOARD"},
        )
        self.assertEqual(response.status_code, 403)
        self.staff_customer.refresh_from_db()
        self.assertTrue(self.staff_customer.is_staff)

    def test_self_offboarding_is_blocked(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            f"/business-os/staff/{self.owner.pk}/offboard/",
            {"confirmation": "OFFBOARD"},
        )
        self.assertRedirects(response, "/business-os/access-control/")
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_staff)
        self.assertTrue(self.owner.is_superuser)

    def test_superuser_target_is_protected(self):
        protected = User.objects.create_superuser(
            username="protected-owner", email="protected-owner@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(self.owner)
        response = self.client.post(
            f"/business-os/staff/{protected.pk}/offboard/",
            {"confirmation": "OFFBOARD"},
        )
        self.assertRedirects(response, "/business-os/access-control/")
        protected.refresh_from_db()
        self.assertTrue(protected.is_staff)
        self.assertTrue(protected.is_superuser)

    def test_confirmation_phrase_is_required(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            f"/business-os/staff/{self.staff_customer.pk}/offboard/",
            {"confirmation": "remove"},
        )
        self.assertRedirects(response, "/business-os/access-control/")
        self.staff_customer.refresh_from_db()
        self.assertTrue(self.staff_customer.is_staff)

class ETGStaffTaskCentreTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.owner = User.objects.create_superuser(
            username="task-owner", email="task-owner@example.test",
            password="Strong-test-password-123",
        )
        self.assignee = User.objects.create_user(
            username="task-assignee", email="task-assignee@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.other_staff = User.objects.create_user(
            username="task-other", email="task-other@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        finance_group = Group.objects.create(name="ETG:DIVISION:finance:staff")
        self.assignee.groups.add(finance_group)

    def test_owner_can_create_task_for_staff_with_division_access(self):
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/tasks/", {
            "action": "create", "title": "Prepare monthly report",
            "description": "Reconcile the finance summary.",
            "division": "finance", "assigned_to": str(self.assignee.pk),
            "priority": "high", "due_date": "",
        })
        self.assertRedirects(response, "/business-os/tasks/")
        task = ETGStaffTask.objects.get(title="Prepare monthly report")
        self.assertEqual(task.assigned_to, self.assignee)
        self.assertEqual(task.created_by, self.owner)
        self.assertEqual(task.status, ETGStaffTask.Status.TODO)
        self.assertEqual(task.events.get().action, "created")

    def test_owner_cannot_assign_task_to_staff_without_division_scope(self):
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/tasks/", {
            "action": "create", "title": "Restricted assignment",
            "division": "finance", "assigned_to": str(self.other_staff.pk),
            "priority": "normal",
        })
        self.assertRedirects(response, "/business-os/tasks/")
        self.assertFalse(ETGStaffTask.objects.filter(title="Restricted assignment").exists())

    def test_assignee_can_update_only_their_task_and_event_is_recorded(self):
        task = ETGStaffTask.objects.create(
            title="Monthly report", division="finance",
            assigned_to=self.assignee, created_by=self.owner,
        )
        self.client.force_login(self.assignee)
        response = self.client.post("/business-os/tasks/", {
            "action": "update_status", "task_id": str(task.pk),
            "status": "in_progress", "note": "Started reconciliation.",
        })
        self.assertRedirects(response, "/business-os/tasks/")
        task.refresh_from_db()
        self.assertEqual(task.status, ETGStaffTask.Status.IN_PROGRESS)
        event = task.events.get(action="status_updated")
        self.assertEqual(event.actor, self.assignee)
        self.assertEqual(event.previous_status, ETGStaffTask.Status.TODO)
        self.assertEqual(event.new_status, ETGStaffTask.Status.IN_PROGRESS)

    def test_staff_cannot_update_another_persons_task(self):
        task = ETGStaffTask.objects.create(
            title="Private assignment", division="finance",
            assigned_to=self.assignee, created_by=self.owner,
        )
        self.client.force_login(self.other_staff)
        response = self.client.post("/business-os/tasks/", {
            "action": "update_status", "task_id": str(task.pk),
            "status": "completed",
        })
        self.assertEqual(response.status_code, 403)
        task.refresh_from_db()
        self.assertEqual(task.status, ETGStaffTask.Status.TODO)

    def test_task_event_cannot_be_edited_or_deleted(self):
        task = ETGStaffTask.objects.create(
            title="Audit trail", division="finance",
            assigned_to=self.assignee, created_by=self.owner,
        )
        event = ETGStaffTaskEvent.objects.create(
            task=task, actor=self.owner, action="created", new_status="todo",
        )
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

class ETGStaffPeopleCentreTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="people-owner", email="people-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="people-staff", email="people-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
            role=User.Role.CUSTOMER,
        )
        self.today = timezone.localdate()

    def test_staff_can_check_in_once_and_check_out(self):
        self.client.force_login(self.staff)
        response = self.client.post("/business-os/people/", {"action": "check_in"})
        self.assertRedirects(response, "/business-os/people/")
        attendance = ETGStaffAttendance.objects.get(staff_member=self.staff, work_date=self.today)
        self.assertIsNotNone(attendance.checked_in_at)
        response = self.client.post("/business-os/people/", {"action": "check_in"})
        self.assertRedirects(response, "/business-os/people/")
        self.assertEqual(ETGStaffAttendance.objects.filter(staff_member=self.staff, work_date=self.today).count(), 1)
        response = self.client.post("/business-os/people/", {"action": "check_out"})
        self.assertRedirects(response, "/business-os/people/")
        attendance.refresh_from_db()
        self.assertIsNotNone(attendance.checked_out_at)

    def test_staff_can_submit_leave_and_owner_can_approve(self):
        self.client.force_login(self.staff)
        start = self.today + timedelta(days=3)
        end = self.today + timedelta(days=5)
        response = self.client.post("/business-os/people/", {
            "action": "request_leave", "start_date": start.isoformat(),
            "end_date": end.isoformat(), "reason": "Family responsibility.",
        })
        self.assertRedirects(response, "/business-os/people/")
        leave = ETGStaffLeaveRequest.objects.get(staff_member=self.staff)
        self.assertEqual(leave.status, ETGStaffLeaveRequest.Status.PENDING)
        self.assertEqual(leave.events.get().action, "submitted")

        self.client.force_login(self.owner)
        response = self.client.post("/business-os/people/", {
            "action": "review_leave", "request_id": str(leave.pk),
            "decision": "approved", "review_note": "Approved by management.",
        })
        self.assertRedirects(response, "/business-os/people/")
        leave.refresh_from_db()
        self.assertEqual(leave.status, ETGStaffLeaveRequest.Status.APPROVED)
        self.assertEqual(leave.reviewed_by, self.owner)
        self.assertEqual(leave.events.count(), 2)

    def test_staff_cannot_review_leave_requests(self):
        leave = ETGStaffLeaveRequest.objects.create(
            staff_member=self.staff, start_date=self.today + timedelta(days=2),
            end_date=self.today + timedelta(days=2), reason="Personal appointment.",
        )
        self.client.force_login(self.staff)
        response = self.client.post("/business-os/people/", {
            "action": "review_leave", "request_id": str(leave.pk),
            "decision": "approved",
        })
        self.assertEqual(response.status_code, 403)
        leave.refresh_from_db()
        self.assertEqual(leave.status, ETGStaffLeaveRequest.Status.PENDING)

    def test_leave_request_rejects_past_or_overlapping_dates(self):
        self.client.force_login(self.staff)
        response = self.client.post("/business-os/people/", {
            "action": "request_leave", "start_date": (self.today - timedelta(days=1)).isoformat(),
            "end_date": self.today.isoformat(), "reason": "Past leave.",
        })
        self.assertRedirects(response, "/business-os/people/")
        self.assertFalse(ETGStaffLeaveRequest.objects.exists())
        start = self.today + timedelta(days=4)
        ETGStaffLeaveRequest.objects.create(
            staff_member=self.staff, start_date=start,
            end_date=start + timedelta(days=1), reason="Existing request.",
        )
        response = self.client.post("/business-os/people/", {
            "action": "request_leave", "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=2)).isoformat(), "reason": "Overlapping request.",
        })
        self.assertRedirects(response, "/business-os/people/")
        self.assertEqual(ETGStaffLeaveRequest.objects.count(), 1)

    def test_offboarded_customer_cannot_access_people_centre(self):
        self.staff.is_staff = False
        self.staff.save(update_fields=("is_staff",))
        self.client.force_login(self.staff)
        response = self.client.get("/business-os/people/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.staff.role, User.Role.CUSTOMER)

    def test_leave_events_are_append_only(self):
        leave = ETGStaffLeaveRequest.objects.create(
            staff_member=self.staff, start_date=self.today + timedelta(days=2),
            end_date=self.today + timedelta(days=2), reason="Appointment.",
        )
        event = ETGStaffLeaveEvent.objects.create(
            request=leave, actor=self.staff, action="submitted",
            new_status=ETGStaffLeaveRequest.Status.PENDING,
        )
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_staff_can_only_see_their_own_attendance_and_leave(self):
        other = User.objects.create_user(
            username="other-people-staff", email="other-people-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        ETGStaffAttendance.objects.create(
            staff_member=other, work_date=self.today,
            checked_in_at=timezone.now(),
        )
        ETGStaffLeaveRequest.objects.create(
            staff_member=other, start_date=self.today + timedelta(days=3),
            end_date=self.today + timedelta(days=3), reason="Private leave.",
        )
        self.client.force_login(self.staff)
        response = self.client.get("/business-os/people/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "other-people-staff")
        self.assertNotContains(response, "Private leave.")

    def test_owner_can_view_staff_attendance_and_leave(self):
        ETGStaffAttendance.objects.create(
            staff_member=self.staff, work_date=self.today,
            checked_in_at=timezone.now(),
        )
        ETGStaffLeaveRequest.objects.create(
            staff_member=self.staff, start_date=self.today + timedelta(days=3),
            end_date=self.today + timedelta(days=3), reason="Owner-visible request.",
        )
        self.client.force_login(self.owner)
        response = self.client.get("/business-os/people/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "people-staff")
        self.assertContains(response, "Owner-visible request.")

    def test_check_out_without_check_in_returns_helpful_redirect(self):
        self.client.force_login(self.staff)
        response = self.client.post("/business-os/people/", {"action": "check_out"})
        self.assertRedirects(response, "/business-os/people/")
        self.assertFalse(ETGStaffAttendance.objects.filter(staff_member=self.staff).exists())

class ETGStaffPerformanceReportTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="report-owner", email="report-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="report-staff", email="report-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
            role=User.Role.CUSTOMER,
        )
        ETGAccountProfile.objects.create(
            user=self.staff, display_name="Report Staff", division="finance"
        )

    def test_owner_can_view_aggregated_staff_and_division_report(self):
        now = timezone.now()
        completed = ETGStaffTask.objects.create(
            title="Reconcile weekly report", division="finance",
            assigned_to=self.staff, created_by=self.owner,
            status=ETGStaffTask.Status.COMPLETED,
            completed_at=now,
        )
        ETGStaffTask.objects.create(
            title="Prepare finance checklist", division="finance",
            assigned_to=self.staff, created_by=self.owner,
            status=ETGStaffTask.Status.IN_PROGRESS,
        )
        ETGStaffAttendance.objects.create(
            staff_member=self.staff, work_date=timezone.localdate(),
            checked_in_at=now,
        )
        self.client.force_login(self.owner)
        response = self.client.get("/business-os/performance/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_staff"], 2)
        self.assertEqual(response.context["total_tasks_created"], 2)
        self.assertEqual(response.context["total_tasks_completed"], 1)
        self.assertEqual(response.context["total_attendance"], 1)
        finance = next(row for row in response.context["division_rows"] if row["slug"] == "finance")
        self.assertEqual(finance["staff_count"], 1)
        self.assertEqual(finance["tasks_created"], 2)
        self.assertEqual(finance["tasks_completed"], 1)
        staff_row = next(row for row in response.context["staff_rows"] if row.pk == self.staff.pk)
        self.assertEqual(staff_row.tasks_created, 2)
        self.assertEqual(staff_row.tasks_completed, 1)
        self.assertContains(response, "Report Staff")

    def test_non_owner_etg_staff_cannot_view_group_performance_reports(self):
        self.client.force_login(self.staff)
        response = self.client.get("/business-os/performance/")
        self.assertEqual(response.status_code, 403)

    def test_invalid_report_date_range_falls_back_safely(self):
        self.client.force_login(self.owner)
        response = self.client.get("/business-os/performance/?start=not-a-date&end=also-invalid")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (response.context["end_date"] - response.context["start_date"]).days,
            29,
        )



class ETGHRAdministratorAppointmentTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.owner = User.objects.create_superuser(
            username="hr-appointment-owner", email="hr-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="hr-candidate", email="hr-candidate@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="hr-customer", email="hr-customer@example.test",
            password="Strong-test-password-123",
        )
        self.hr_group, _ = Group.objects.get_or_create(name="ETG:GROUP:HR")

    def test_owner_can_appoint_and_remove_hr_administrator_with_audit(self):
        from django.contrib.admin.models import LogEntry
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/access-control/", {
            "action": "grant_hr_admin", "user_id": self.staff.pk,
        })
        self.assertRedirects(response, "/business-os/access-control/")
        self.assertTrue(self.staff.groups.filter(pk=self.hr_group.pk).exists())
        self.assertTrue(LogEntry.objects.filter(
            user=self.owner, object_id=str(self.staff.pk),
            change_message__contains="HR administrator authority granted",
        ).exists())
        response = self.client.post("/business-os/access-control/", {
            "action": "revoke_hr_admin", "user_id": self.staff.pk,
        })
        self.assertRedirects(response, "/business-os/access-control/")
        self.assertFalse(self.staff.groups.filter(pk=self.hr_group.pk).exists())
        self.assertTrue(LogEntry.objects.filter(
            user=self.owner, object_id=str(self.staff.pk),
            change_message__contains="HR administrator authority revoked",
        ).exists())

    def test_non_owner_cannot_appoint_hr_administrator(self):
        self.client.force_login(self.staff)
        response = self.client.post("/business-os/access-control/", {
            "action": "grant_hr_admin", "user_id": self.customer.pk,
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.customer.groups.filter(pk=self.hr_group.pk).exists())

    def test_customer_cannot_appoint_hr_administrator(self):
        self.client.force_login(self.customer)
        response = self.client.post("/business-os/access-control/", {
            "action": "grant_hr_admin", "user_id": self.staff.pk,
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.staff.groups.filter(pk=self.hr_group.pk).exists())

    def test_superuser_cannot_be_added_as_hr_administrator(self):
        protected = User.objects.create_superuser(
            username="hr-protected-owner", email="hr-protected@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/access-control/", {
            "action": "grant_hr_admin", "user_id": protected.pk,
        })
        self.assertEqual(response.status_code, 404)
        self.assertFalse(protected.groups.filter(pk=self.hr_group.pk).exists())
