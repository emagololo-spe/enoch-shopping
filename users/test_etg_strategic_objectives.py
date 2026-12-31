from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import ETGStrategicObjective, ETGStrategicObjectiveEvent


User = get_user_model()


class ETGStrategicObjectiveTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="group-owner", email="owner@example.test", password="test-pass-123"
        )
        self.staff = User.objects.create_user(
            username="division-lead", email="lead@example.test",
            password="test-pass-123", is_staff=True,
        )
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:finance:staff"))
        self.other_staff = User.objects.create_user(
            username="other-staff", email="other@example.test",
            password="test-pass-123", is_staff=True,
        )

    def test_owner_can_create_objective_for_scoped_staff_and_audit_creation(self):
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/objectives/", {
            "action": "create",
            "title": "Launch financial controls",
            "description": "Establish reviewed finance procedures.",
            "division": "finance",
            "owner": self.staff.pk,
            "target_date": "2027-03-31",
        })
        self.assertEqual(response.status_code, 302)
        objective = ETGStrategicObjective.objects.get(title="Launch financial controls")
        self.assertEqual(objective.owner, self.staff)
        self.assertEqual(objective.created_by, self.owner)
        self.assertEqual(objective.progress_percent, 0)
        self.assertEqual(objective.status, ETGStrategicObjective.Status.PLANNED)
        self.assertEqual(objective.events.count(), 1)
        self.assertEqual(objective.events.get().action, "created")

    def test_owner_cannot_assign_objective_without_division_scope(self):
        self.client.force_login(self.owner)
        response = self.client.post("/business-os/objectives/", {
            "action": "create", "title": "Unscoped objective",
            "division": "finance", "owner": self.other_staff.pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ETGStrategicObjective.objects.filter(title="Unscoped objective").exists())

    def test_assigned_staff_can_update_progress_and_event_is_append_only(self):
        objective = ETGStrategicObjective.objects.create(
            title="Finance controls", division="finance", owner=self.staff,
            created_by=self.owner,
        )
        self.client.force_login(self.staff)
        response = self.client.post("/business-os/objectives/", {
            "action": "update_progress", "objective_id": objective.pk,
            "progress": "45", "status": "active", "note": "Initial review complete.",
        })
        self.assertEqual(response.status_code, 302)
        objective.refresh_from_db()
        self.assertEqual(objective.progress_percent, 45)
        self.assertEqual(objective.status, ETGStrategicObjective.Status.ACTIVE)
        event = objective.events.latest("occurred_at")
        self.assertEqual(event.previous_progress, 0)
        self.assertEqual(event.new_progress, 45)
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_staff_cannot_mark_objective_complete_or_set_100_percent(self):
        objective = ETGStrategicObjective.objects.create(
            title="Finance controls", division="finance", owner=self.staff,
            created_by=self.owner,
        )
        self.client.force_login(self.staff)
        self.client.post("/business-os/objectives/", {
            "action": "update_progress", "objective_id": objective.pk,
            "progress": "100", "status": "completed",
        })
        objective.refresh_from_db()
        self.assertEqual(objective.progress_percent, 0)
        self.assertEqual(objective.status, ETGStrategicObjective.Status.PLANNED)

    def test_staff_cannot_view_or_update_another_staff_members_objectives(self):
        objective = ETGStrategicObjective.objects.create(
            title="Private division objective", division="finance",
            owner=self.staff, created_by=self.owner,
        )
        self.client.force_login(self.other_staff)
        response = self.client.get("/business-os/objectives/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Private division objective")
        response = self.client.post("/business-os/objectives/", {
            "action": "update_progress", "objective_id": objective.pk,
            "progress": "50", "status": "active",
        })
        self.assertEqual(response.status_code, 403)
        objective.refresh_from_db()
        self.assertEqual(objective.progress_percent, 0)

    def test_marketplace_customer_cannot_open_objective_centre(self):
        customer = User.objects.create_user(
            username="market-customer", email="customer@example.test",
            password="test-pass-123", role=User.Role.CUSTOMER,
        )
        self.client.force_login(customer)
        response = self.client.get("/business-os/objectives/")
        self.assertEqual(response.status_code, 403)
