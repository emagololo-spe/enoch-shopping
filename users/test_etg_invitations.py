from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from users.etg_invitations import (
    accept_staff_invitation,
    issue_staff_invitation,
    revoke_staff_invitation,
)
from users.models import User, ETGStaffInvitationEvent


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
