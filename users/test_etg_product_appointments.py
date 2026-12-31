from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import Client, TestCase

from .etg_access_services import appoint_product_owner, revoke_product_owner
from .models import ETGAccessControlEvent, ETGProductOwnerAppointment

User = get_user_model()


class ETGProductOwnerAppointmentTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="product-group-owner", email="product-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="product-staff", email="product-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.second_staff = User.objects.create_user(
            username="product-staff-two", email="product-staff-two@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="product-customer", email="product-customer@example.test",
            password="Strong-test-password-123",
        )

    def test_group_owner_can_appoint_active_staff_and_audit_it(self):
        appointment, changed = appoint_product_owner(
            actor=self.owner, product_slug="enock-shopping",
            target_user_id=self.staff.pk, note="Own product delivery readiness.",
        )
        self.assertTrue(changed)
        self.assertEqual(appointment.owner, self.staff)
        self.assertTrue(appointment.is_active)
        event = ETGAccessControlEvent.objects.get()
        self.assertEqual(event.action, ETGAccessControlEvent.Action.PRODUCT_OWNER_GRANTED)
        self.assertEqual(event.target, self.staff)
        self.assertEqual(event.role, "product_owner")

    def test_reappointment_replaces_previous_owner_and_preserves_history(self):
        first, _ = appoint_product_owner(
            actor=self.owner, product_slug="academy", target_user_id=self.staff.pk,
        )
        second, changed = appoint_product_owner(
            actor=self.owner, product_slug="academy", target_user_id=self.second_staff.pk,
        )
        self.assertTrue(changed)
        first.refresh_from_db()
        self.assertFalse(first.is_active)
        self.assertEqual(first.revoked_by, self.owner)
        self.assertTrue(second.is_active)
        self.assertEqual(
            list(ETGAccessControlEvent.objects.order_by("pk").values_list("action", flat=True)),
            [
                ETGAccessControlEvent.Action.PRODUCT_OWNER_GRANTED,
                ETGAccessControlEvent.Action.PRODUCT_OWNER_REVOKED,
                ETGAccessControlEvent.Action.PRODUCT_OWNER_GRANTED,
            ],
        )
        self.assertEqual(ETGProductOwnerAppointment.objects.filter(product_slug="academy", is_active=True).count(), 1)

    def test_reappointing_same_owner_is_idempotent(self):
        appoint_product_owner(
            actor=self.owner, product_slug="academy", target_user_id=self.staff.pk,
        )
        _appointment, changed = appoint_product_owner(
            actor=self.owner, product_slug="academy", target_user_id=self.staff.pk,
        )
        self.assertFalse(changed)
        self.assertEqual(ETGAccessControlEvent.objects.count(), 1)

    def test_only_group_owner_can_appoint_or_revoke(self):
        with self.assertRaises(PermissionDenied):
            appoint_product_owner(
                actor=self.staff, product_slug="academy", target_user_id=self.staff.pk,
            )
        appoint_product_owner(
            actor=self.owner, product_slug="academy", target_user_id=self.staff.pk,
        )
        with self.assertRaises(PermissionDenied):
            revoke_product_owner(actor=self.staff, product_slug="academy")
        self.assertEqual(ETGAccessControlEvent.objects.count(), 1)

    def test_customer_and_inactive_or_superuser_targets_are_rejected(self):
        with self.assertRaises(ValidationError):
            appoint_product_owner(
                actor=self.owner, product_slug="academy", target_user_id=self.customer.pk,
            )
        with self.assertRaises(ValidationError):
            appoint_product_owner(
                actor=self.owner, product_slug="academy", target_user_id=self.owner.pk,
            )
        self.staff.is_active = False
        self.staff.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            appoint_product_owner(
                actor=self.owner, product_slug="academy", target_user_id=self.staff.pk,
            )
        self.assertEqual(ETGProductOwnerAppointment.objects.count(), 0)

    def test_unknown_product_is_rejected(self):
        with self.assertRaises(ValidationError):
            appoint_product_owner(
                actor=self.owner, product_slug="made-up-product", target_user_id=self.staff.pk,
            )

    def test_revocation_preserves_appointment_and_records_event(self):
        appointment, _ = appoint_product_owner(
            actor=self.owner, product_slug="academy", target_user_id=self.staff.pk,
        )
        revoked = revoke_product_owner(
            actor=self.owner, product_slug="academy", note="Role transition.",
        )
        appointment.refresh_from_db()
        self.assertEqual(revoked.pk, appointment.pk)
        self.assertFalse(appointment.is_active)
        self.assertIsNotNone(appointment.revoked_at)
        self.assertEqual(ETGAccessControlEvent.objects.count(), 2)

    def test_group_owner_governance_page_lists_and_controls_appointments(self):
        client = Client()
        client.force_login(self.owner)
        response = client.get("/business-os/product-governance/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Appoint or replace product owner")
        response = client.post("/business-os/product-governance/", {
            "action": "appoint", "product_slug": "enock-shopping",
            "target_user_id": self.staff.pk, "note": "Marketplace accountability",
        })
        self.assertRedirects(response, "/business-os/product-governance/")
        response = client.get("/business-os/product-governance/")
        self.assertContains(response, self.staff.username)
        self.assertContains(response, "Revoke appointment")

    def test_non_owner_cannot_access_governance_page_or_appoint(self):
        client = Client()
        client.force_login(self.staff)
        self.assertEqual(client.get("/business-os/product-governance/").status_code, 403)
        response = client.post("/business-os/product-governance/", {
            "action": "appoint", "product_slug": "enock-shopping",
            "target_user_id": self.staff.pk,
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ETGProductOwnerAppointment.objects.count(), 0)
