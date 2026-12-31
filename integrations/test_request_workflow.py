from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.contrib.auth.models import Group

from users.models import User, ETGProductOwnerAppointment
from .request_models import IntegrationRequest, IntegrationRequestEvent, IntegrationRequestReview, IntegrationReleaseGate, IntegrationReleaseGateEvent
from .request_services import (submit_integration_request, transition_integration_request, assign_integration_request_review, submit_integration_review, save_integration_release_assessment, RELEASE_CHECK_FIELDS)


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


    def test_finance_flag_requires_independent_finance_supervisor_review(self):
        request = submit_integration_request(
            actor=self.product_owner,
            payload=self.payload(risk_flags=["money_movement"]),
        )
        finance_reviewer = User.objects.create_user(
            username="finance-reviewer", email="finance-reviewer@example.test",
            password="Safe-pass-123!", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")
        finance_reviewer.groups.add(group)
        review = assign_integration_request_review(
            actor=self.owner, request_id=request.pk,
            review_type=IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE,
            reviewer_id=finance_reviewer.pk,
        )
        self.assertEqual(review.status, IntegrationRequestReview.Status.PENDING)
        security_reviewer = User.objects.create_user(
            username="security-reviewer", email="security-reviewer@example.test",
            password="Safe-pass-123!", is_staff=True,
        )
        security_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:cybersecurity:supervisor")
        security_reviewer.groups.add(security_group)
        security_review = assign_integration_request_review(
            actor=self.owner, request_id=request.pk,
            review_type=IntegrationRequestReview.ReviewType.SECURITY,
            reviewer_id=security_reviewer.pk,
        )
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
                note="Not ready until independent review.",
            )
        self.client.force_login(finance_reviewer)
        submitted = submit_integration_review(
            actor=finance_reviewer, review_id=review.pk,
            outcome=IntegrationRequestReview.Status.APPROVED,
            note="Provider settlement and compliance controls reviewed.",
        )
        self.assertEqual(submitted.status, IntegrationRequestReview.Status.APPROVED)
        submit_integration_review(
            actor=security_reviewer, review_id=security_review.pk,
            outcome=IntegrationRequestReview.Status.APPROVED,
            note="Webhook and access boundary review completed.",
        )
        approved = transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.APPROVED,
            note="Finance review completed; governance approval only.",
        )
        self.assertEqual(approved.status, IntegrationRequest.Status.APPROVED)

    def test_reviewer_without_required_division_scope_cannot_be_assigned(self):
        request = submit_integration_request(
            actor=self.product_owner,
            payload=self.payload(risk_flags=["money_movement"]),
        )
        with self.assertRaises(ValidationError):
            assign_integration_request_review(
                actor=self.owner, request_id=request.pk,
                review_type=IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE,
                reviewer_id=self.other_staff.pk,
            )

    def test_only_assigned_reviewer_can_submit_review(self):
        request = submit_integration_request(
            actor=self.product_owner,
            payload=self.payload(risk_flags=["money_movement"]),
        )
        finance_reviewer = User.objects.create_user(
            username="finance-reviewer-two", email="finance-reviewer-two@example.test",
            password="Safe-pass-123!", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")
        finance_reviewer.groups.add(group)
        review = assign_integration_request_review(
            actor=self.owner, request_id=request.pk,
            review_type=IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE,
            reviewer_id=finance_reviewer.pk,
        )
        with self.assertRaises(PermissionDenied):
            submit_integration_review(
                actor=self.other_staff, review_id=review.pk,
                outcome=IntegrationRequestReview.Status.APPROVED,
                note="Attempted by unassigned user.",
            )


    def test_group_owner_can_reassign_review_for_a_new_cycle(self):
        request = submit_integration_request(
            actor=self.product_owner,
            payload=self.payload(risk_flags=["money_movement"]),
        )
        reviewer = User.objects.create_user(
            username="finance-reviewer-cycle", email="finance-cycle@example.test",
            password="Safe-pass-123!", is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name="ETG:DIVISION:finance:supervisor")
        reviewer.groups.add(group)
        review = assign_integration_request_review(
            actor=self.owner, request_id=request.pk,
            review_type=IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE,
            reviewer_id=reviewer.pk,
        )
        submit_integration_review(
            actor=reviewer, review_id=review.pk,
            outcome=IntegrationRequestReview.Status.CHANGES_REQUESTED,
            note="Please provide evidence of settlement reconciliation.",
        )
        reopened = assign_integration_request_review(
            actor=self.owner, request_id=request.pk,
            review_type=IntegrationRequestReview.ReviewType.FINANCE_COMPLIANCE,
            reviewer_id=reviewer.pk,
        )
        self.assertEqual(reopened.status, IntegrationRequestReview.Status.PENDING)
        self.assertIsNone(reopened.reviewed_at)
        self.assertEqual(request.events.filter(action="finance_compliance_changes_requested").count(), 1)


    def _approved_request(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.IN_REVIEW,
        )
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.RECOMMENDED,
        )
        return transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.APPROVED,
            note="Approved for controlled release assessment only.",
        )

    def test_release_gate_requires_every_check_before_staging_readiness(self):
        request = self._approved_request()
        checks = {field: True for field in RELEASE_CHECK_FIELDS}
        checks["sandbox_tested"] = False
        with self.assertRaises(ValidationError):
            save_integration_release_assessment(
                actor=self.owner, request_id=request.pk, checks=checks,
                evidence_summary="Sandbox run evidence is incomplete.",
                ready_for_staging=True,
            )

    def test_product_owner_can_submit_assessment_but_only_group_owner_can_mark_staging_ready(self):
        request = self._approved_request()
        checks = {field: True for field in RELEASE_CHECK_FIELDS}
        draft = save_integration_release_assessment(
            actor=self.product_owner, request_id=request.pk, checks=checks,
            evidence_summary="All isolated sandbox and control evidence reviewed.",
            evidence_url="https://example.org/evidence/run-123",
            ready_for_staging=False,
        )
        self.assertEqual(draft.status, IntegrationReleaseGate.Status.DRAFT)
        with self.assertRaises(PermissionDenied):
            save_integration_release_assessment(
                actor=self.product_owner, request_id=request.pk, checks=checks,
                evidence_summary="Attempted self-approval.",
                ready_for_staging=True,
            )
        ready = save_integration_release_assessment(
            actor=self.owner, request_id=request.pk, checks=checks,
            evidence_summary="Group Owner verified the evidence package.",
            evidence_url="https://example.org/evidence/run-123",
            ready_for_staging=True,
        )
        self.assertEqual(ready.status, IntegrationReleaseGate.Status.READY_FOR_STAGING)
        self.assertEqual(ready.events.count(), 2)

    def test_release_gate_rejects_unapproved_request_and_non_https_evidence(self):
        request = submit_integration_request(actor=self.product_owner, payload=self.payload())
        checks = {field: True for field in RELEASE_CHECK_FIELDS}
        with self.assertRaises(ValidationError):
            save_integration_release_assessment(
                actor=self.owner, request_id=request.pk, checks=checks,
                evidence_summary="Not approved request.",
            )
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.IN_REVIEW,
        )
        transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.RECOMMENDED,
        )
        approved = transition_integration_request(
            actor=self.owner, request_id=request.pk,
            new_status=IntegrationRequest.Status.APPROVED,
            note="Approved for controlled release assessment.",
        )
        with self.assertRaises(ValidationError):
            save_integration_release_assessment(
                actor=self.owner, request_id=approved.pk, checks=checks,
                evidence_summary="Evidence link must be HTTPS.",
                evidence_url="http://example.org/evidence",
            )
