from django.contrib.auth import get_user_model
from django.test import TestCase
from django.contrib.auth.models import Group


class ETGHealthCentreTests(TestCase):
    def test_health_centre_requires_staff_login(self):
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/etg/login/", response.url)

    def test_marketplace_customer_cannot_open_health_centre(self):
        user = get_user_model().objects.create_user(
            username="health-customer", email="health-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 403)

    def test_staff_can_view_read_only_health_overview(self):
        user = get_user_model().objects.create_user(
            username="health-staff", email="health-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        group = Group.objects.create(name="ETG:DIVISION:infrastructure:supervisor")
        user.groups.add(group)
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Application Health &amp; Quality Centre")
        self.assertContains(response, "Database connection")
        self.assertContains(response, "Background workers")
        self.assertContains(response, "External integrations")
        self.assertContains(response, "read-only")
        self.assertIn("no-cache", response["Cache-Control"])

    def test_ordinary_staff_without_operations_scope_is_forbidden(self):
        user = get_user_model().objects.create_user(
            username="ordinary-staff", email="ordinary-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_view_health_centre(self):
        user = get_user_model().objects.create_superuser(
            username="health-owner", email="health-owner@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)


    def test_health_centre_reports_payment_readiness_without_exposing_credentials(self):
        from unittest.mock import patch

        user = get_user_model().objects.create_superuser(
            username="health-payment-owner", email="health-payment-owner@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_login(user)
        with patch.dict("os.environ", {
            "MTN_MOMO_SUBSCRIPTION_KEY": "private-subscription-value",
            "MTN_MOMO_API_USER": "private-api-user",
            "MTN_MOMO_API_KEY": "private-api-key",
            "MTN_MOMO_BASE_URL": "https://sandbox.momodeveloper.mtn.com",
            "MTN_MOMO_TARGET_ENVIRONMENT": "sandbox",
            "STRIPE_SECRET_KEY": "sk_test_private-value",
            "STRIPE_WEBHOOK_SECRET": "whsec_private-value",
        }, clear=False):
            response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "MTN MoMo collection and status")
        self.assertContains(response, "Airtel Money Uganda")
        self.assertContains(response, "Card processing")
        self.assertContains(response, "Payment webhooks")
        self.assertNotContains(response, "private-subscription-value")
        self.assertNotContains(response, "private-api-key")
        self.assertNotContains(response, "sk_test_private-value")
        self.assertContains(response, "fail-closed")
        self.assertContains(response, "Stripe signed-event verification")
        self.assertNotContains(response, "whsec_private-value")

    def test_public_liveness_endpoint_discloses_no_diagnostic_details(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "etg-platform"})
        self.assertIn("no-store", response["Cache-Control"])

    def test_health_centre_summarises_worker_heartbeats_without_exposing_instance_ids(self):
        from datetime import timedelta
        from django.utils import timezone
        from integrations.models import ETGWorkerHeartbeat
        user = get_user_model().objects.create_superuser(username="health-worker-owner", email="health-worker-owner@example.test", password="Strong-test-password-123")
        now = timezone.now()
        ETGWorkerHeartbeat.objects.create(worker_name="trade-scan", instance_id="private-instance-123", status=ETGWorkerHeartbeat.Status.RUNNING, started_at=now - timedelta(minutes=10), last_seen_at=now)
        ETGWorkerHeartbeat.objects.create(worker_name="media-scan", instance_id="private-stale-instance", status=ETGWorkerHeartbeat.Status.RUNNING, started_at=now - timedelta(hours=2), last_seen_at=now - timedelta(hours=1))
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        worker_check = next(item for item in response.context["checks"] if item["label"] == "Background workers")
        self.assertEqual(worker_check["status"], "attention")
        self.assertIn("1 running worker heartbeat(s) are fresh", worker_check["detail"])
        self.assertIn("1 running heartbeat(s) are stale", worker_check["detail"])
        self.assertNotContains(response, "private-instance-123")

    def test_health_centre_uses_recent_integration_observations(self):
        from django.utils import timezone
        from integrations.models import IntegrationProvider, IntegrationConnection
        user = get_user_model().objects.create_superuser(username="health-integration-owner", email="health-integration-owner@example.test", password="Strong-test-password-123")
        IntegrationConnection.objects.all().delete()
        provider = IntegrationProvider.objects.create(name="Health Test Provider", slug="health-test-provider", category=IntegrationProvider.Category.OTHER)
        IntegrationConnection.objects.create(provider=provider, status=IntegrationConnection.Status.AVAILABLE, health_status="healthy", last_health_check_at=timezone.now())
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        integration_check = next(item for item in response.context["checks"] if item["label"] == "External integrations")
        self.assertEqual(integration_check["status"], "ok")
        self.assertIn("All 1 integration connection(s) have a recent healthy observation", integration_check["detail"])

    def test_health_centre_summarises_incidents_without_disclosing_descriptions(self):
        from integrations.models import ETGOperationalIncident
        user = get_user_model().objects.create_superuser(username="health-incident-owner", email="health-incident-owner@example.test", password="Strong-test-password-123")
        ETGOperationalIncident.objects.create(title="Queue backlog", summary="Private diagnostic description.", source="test", severity=ETGOperationalIncident.Severity.CRITICAL, created_by=user)
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        self.assertEqual(response.status_code, 200)
        incident_check = next(item for item in response.context["checks"] if item["label"] == "Operational incident register")
        self.assertEqual(incident_check["status"], "attention")
        self.assertIn("1 critical active incident(s)", incident_check["detail"])
        self.assertNotContains(response, "Private diagnostic description.")
    def test_health_centre_does_not_treat_recent_unknown_integration_state_as_healthy(self):
        from django.utils import timezone
        from integrations.models import IntegrationProvider, IntegrationConnection
        user = get_user_model().objects.create_superuser(username="health-unknown-owner", email="health-unknown-owner@example.test", password="Strong-test-password-123")
        IntegrationConnection.objects.all().delete()
        provider = IntegrationProvider.objects.create(name="Unknown State Provider", slug="unknown-state-provider", category=IntegrationProvider.Category.OTHER)
        IntegrationConnection.objects.create(provider=provider, health_status="unknown", last_health_check_at=timezone.now())
        self.client.force_login(user)
        response = self.client.get("/business-os/health/")
        integration_check = next(item for item in response.context["checks"] if item["label"] == "External integrations")
        self.assertEqual(integration_check["status"], "unknown")
        self.assertIn("recent result(s) are unknown", integration_check["detail"])

    def test_cache_health_performs_read_only_runtime_check(self):
        from unittest.mock import patch
        from config.health import _cache_status

        with patch("django.core.cache.cache.get", return_value=None) as cache_get:
            result = _cache_status()
        self.assertEqual(result["status"], "ok")
        cache_get.assert_called_once_with("etg:health:read-probe")
        self.assertIn("read-only cache operation succeeded", result["detail"])

    def test_cache_health_reports_backend_connection_failure(self):
        from unittest.mock import patch
        from config.health import _cache_status

        with patch("django.core.cache.cache.get", side_effect=OSError("private cache endpoint")):
            result = _cache_status()
        self.assertEqual(result["status"], "attention")
        self.assertNotIn("private cache endpoint", result["detail"])

    def test_health_centre_reports_delivery_and_storage_gates_without_secrets(self):
        from config.health import _configuration_status
        from unittest.mock import patch
        with patch.dict("os.environ", {"ETG_LIVE_MONEY_ENABLED": "false"}, clear=False):
            with patch.multiple(
                "config.health.settings",
                EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                EMAIL_HOST="",
                DEFAULT_FROM_EMAIL="",
                ETG_SMS_BACKEND="",
                ETG_MEDIA_STORAGE_ENABLED=False,
                ETG_TRADE_STORAGE_ENABLED=False,
            ):
                checks = {item["label"]: item for item in _configuration_status()}
        self.assertEqual(checks["Live money safety switch"]["status"], "ok")
        self.assertEqual(checks["SMS verification delivery"]["status"], "attention")
        self.assertEqual(checks["Customer media storage and scanning"]["status"], "attention")
        self.assertEqual(checks["Private trade evidence storage"]["status"], "attention")
        self.assertEqual(checks["Email delivery"]["status"], "attention")
        self.assertNotIn("SECRET", str(checks))
        self.assertNotIn("PASSWORD", str(checks))
