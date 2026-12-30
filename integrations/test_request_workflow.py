from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from users.models import User, ETGProductOwnerAppointment
from .request_models import IntegrationRequest, IntegrationRequestEvent
from .request_services import submit_integration_request, transition_integration_request


class IntegrationRequestWorkflowTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="group-owner", email="owner@example.test", password="Safe-pass-123!",
            is_staff=True, is_superuser=True,
        )
        self.product_owner = User.objects.create_user(
            username="product-owner", email="product@example.test", password="Safe-pass-123!",
            is_staff=True,
        )
        self.other_staff = User.objects.create_user(
            username="other-staff", email="other@example.test", password="Safe-pass-123!",
            is_staff=True,
        )
        ETGProductOwnerAppointment.objects.create(
            product_slug="enock-shopping", owner=self.product_owner,
            appointed_by=self.owner, is_active=True,
        )

    def payload(self, **overrides):
        data = {
            "product_slug": "enock-shopping",
            "capability_name": "marketplace.catalogue.lookup",
            "purpose": "Read public catalogue information.",
            "provider_name": "ETG internal service",
            "documentation_url": "https://example.org/docs",
            "data_classification": "public",
            "requested_scopes": ["catalogue:read"],
            "risk_flags": [],
            "data_fields": "Public product title and price.",
            "auth_summary": "Authenticated server-side permission checks.",
            "audit_summary": "Actor, request id and outcome only.",
            "failure_summary": "Fail closed on timeout.",
            "test_evidence_summary": "Contract tests required.",
        }
        data.update(overrides)
        return data

    def test_active_product_owner_can_submit_and_event_is_created(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        self.assertEqual(request.status, IntegrationRequest.Status.SUBMITTED)
        self.assertEqual(request.events.count(), 1)
        self.assertEqual(request.events.first().action, "submitted")

    def test_unappointed_staff_cannot_submit_for_product(self):
        with self.assertRaises(PermissionDenied):
            submit_integration_request(actor=self.other_staff, payload=self.payload())

    def test_customer_cannot_submit(self):
        customer = User.objects.create_user(
            username="customer", email="customer@example.test", password="Safe-pass-123!",
        )
        with self.assertRaises(PermissionDenied):
            submit_integration_request(actor=customer, payload=self.payload())

    def test_group_owner_can_review_and_approve_but_not_activate(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.IN_REVIEW,
        )
        approved = transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.RECOMMENDED,
        )
        approved = transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.APPROVED,
            note="Governance approval only; activation requires separate release.",
        )
        self.assertEqual(approved.status, IntegrationRequest.Status.APPROVED)
        self.assertEqual(approved.events.count(), 4)
        self.assertEqual(approved.decision_by, self.owner)

    def test_non_owner_cannot_transition_request(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        with self.assertRaises(PermissionDenied):
            transition_integration_request(
                actor=self.product_owner, request_id=request.pk,
                new_status=IntegrationRequest.Status.IN_REVIEW,
            )

    def test_creator_cannot_be_assigned_as_reviewer(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        with self.assertRaises(ValidationError):
            transition_integration_request(
                actor=self.owner, request_id=request.pk,
                new_status=IntegrationRequest.Status.IN_REVIEW,
                reviewer_id=self.product_owner.pk,
            )

    def test_decision_requires_reason(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.IN_REVIEW,
        )
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.RECOMMENDED,
        )
        with self.assertRaises(ValidationError):
            transition_integration_request(
                actor=self.owner, request_id=request.pk,
                new_status=IntegrationRequest.Status.APPROVED,
            )

    def test_event_is_append_only(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        event = request.events.first()
        event.note = "tampered"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()
