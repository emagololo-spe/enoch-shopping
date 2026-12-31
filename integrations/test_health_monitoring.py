from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from users.models import User
from .models import IntegrationProvider, IntegrationConnection, IntegrationHealthEvent
from .services import record_successful_connection_check, record_connection_health_result


class IntegrationHealthMonitoringTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="integration-operator", email="operator@example.test",
            password="Strong-pass-123!", is_staff=True,
        )
        self.provider = IntegrationProvider.objects.create(
            name="Example Provider", slug="example-provider",
            category=IntegrationProvider.Category.OTHER,
        )
        self.connection = IntegrationConnection.objects.create(
            provider=self.provider,
            status=IntegrationConnection.Status.AVAILABLE,
        )

    def test_three_consecutive_failures_degrade_and_raise_connection_attention(self):
        record_successful_connection_check(
            self.connection.pk, verifier=lambda connection: True,
        )
        for _ in range(3):
            self.connection = record_connection_health_result(
                self.connection.pk, outcome=IntegrationHealthEvent.Outcome.FAILURE,
                error_code="provider_unavailable",
            )
        self.assertEqual(self.connection.health_status, "degraded")
        self.assertEqual(self.connection.consecutive_health_failures, 3)
        self.assertEqual(self.connection.status, IntegrationConnection.Status.ERROR)
        self.assertEqual(self.connection.health_events.count(), 3)

    def test_successful_check_resets_failure_counter(self):
        record_connection_health_result(
            self.connection.pk, outcome=IntegrationHealthEvent.Outcome.FAILURE,
            error_code="timeout",
        )
        self.connection = record_connection_health_result(
            self.connection.pk, outcome=IntegrationHealthEvent.Outcome.SUCCESS,
        )
        self.assertEqual(self.connection.health_status, "healthy")
        self.assertEqual(self.connection.consecutive_health_failures, 0)
        self.assertEqual(self.connection.last_health_error_code, "")

    def test_health_success_does_not_reconnect_provider_after_three_failures(self):
        record_successful_connection_check(
            self.connection.pk, verifier=lambda connection: True,
        )
        for _ in range(3):
            record_connection_health_result(
                self.connection.pk, outcome=IntegrationHealthEvent.Outcome.FAILURE,
                error_code="provider_unavailable",
            )
        self.connection = record_connection_health_result(
            self.connection.pk, outcome=IntegrationHealthEvent.Outcome.SUCCESS,
        )
        self.assertEqual(self.connection.health_status, "healthy")
        self.assertEqual(self.connection.status, IntegrationConnection.Status.ERROR)
        # A separate authenticated provider verification is required to restore CONNECTED.
        self.assertIsNotNone(self.connection.last_verified_at)

    def test_manual_check_requires_active_staff(self):
        customer = User.objects.create_user(
            username="customer", email="customer@example.test",
            password="Strong-pass-123!",
        )
        with self.assertRaises(PermissionDenied):
            record_connection_health_result(
                self.connection.pk, outcome=IntegrationHealthEvent.Outcome.SUCCESS,
                source=IntegrationHealthEvent.Source.MANUAL, checked_by=customer,
            )

    def test_unknown_error_codes_are_rejected_without_logging_raw_payloads(self):
        with self.assertRaises(ValidationError):
            record_connection_health_result(
                self.connection.pk, outcome=IntegrationHealthEvent.Outcome.FAILURE,
                error_code="provider returned secret token abc123",
            )
        self.assertEqual(self.connection.health_events.count(), 0)

    def test_health_result_rejects_non_text_outcome_source_and_error_code(self):
        for kwargs in (
            {"outcome": ["success"]},
            {"outcome": IntegrationHealthEvent.Outcome.SUCCESS, "source": ["manual"]},
            {"outcome": IntegrationHealthEvent.Outcome.FAILURE, "error_code": {"secret": "x"}},
        ):
            values = {
                "outcome": IntegrationHealthEvent.Outcome.SUCCESS,
                "source": IntegrationHealthEvent.Source.ADAPTER,
                "error_code": "",
            }
            values.update(kwargs)
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValidationError):
                    record_connection_health_result(self.connection.pk, **values)
        self.assertEqual(self.connection.health_events.count(), 0)

    def test_provider_verifier_exception_fails_closed_without_leaking_exception(self):
        def broken_verifier(_connection):
            raise RuntimeError("provider secret payload must not be exposed")

        result = record_successful_connection_check(
            self.connection.pk, verifier=broken_verifier,
        )
        self.assertEqual(result.status, IntegrationConnection.Status.ERROR)
        self.assertIsNone(result.last_verified_at)

    def test_health_events_are_append_only(self):
        record_connection_health_result(
            self.connection.pk, outcome=IntegrationHealthEvent.Outcome.SUCCESS,
        )
        event = self.connection.health_events.get()
        event.error_code = "changed"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_provider_verification_is_required_to_restore_connected_status(self):
        record_successful_connection_check(
            self.connection.pk, verifier=lambda connection: True,
        )
        for _ in range(3):
            record_connection_health_result(
                self.connection.pk, outcome=IntegrationHealthEvent.Outcome.FAILURE,
                error_code="provider_unavailable",
            )

        # A green health observation is not provider authentication.
        self.connection = record_connection_health_result(
            self.connection.pk, outcome=IntegrationHealthEvent.Outcome.SUCCESS,
        )
        self.assertEqual(self.connection.status, IntegrationConnection.Status.ERROR)

        # Only the separate provider-verification service can reconnect it.
        self.connection = record_successful_connection_check(
            self.connection.pk, verifier=lambda connection: True,
        )
        self.assertEqual(self.connection.status, IntegrationConnection.Status.CONNECTED)
        self.assertIsNotNone(self.connection.last_verified_at)
