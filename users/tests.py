from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.paginator import UnorderedObjectListWarning
import warnings
from django.urls import reverse
from rest_framework.test import APITestCase


User = get_user_model()


class UserRoleEscalationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="customer",
            email="customer@example.com",
            password="Strong-test-password-123",
            role=User.Role.CUSTOMER,
        )
        self.client.force_authenticate(user=self.user)

    def test_profile_update_cannot_change_role(self):
        response = self.client.patch(
            reverse("user-detail", kwargs={"pk": self.user.pk}),
            {"role": User.Role.ADMIN},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.CUSTOMER)

    def test_authenticated_user_cannot_create_accounts_through_viewset(self):
        response = self.client.post(
            reverse("user-list"),
            {
                "username": "attacker",
                "email": "attacker@example.com",
                "role": User.Role.ADMIN,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 405)

    def test_authenticated_user_cannot_delete_accounts_through_viewset(self):
        response = self.client.delete(
            reverse("user-detail", kwargs={"pk": self.user.pk}),
        )
        self.assertEqual(response.status_code, 405)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_ordinary_staff_can_only_list_own_account(self):
        staff = User.objects.create_user(
            username="ordinary-staff-api", email="ordinary-staff-api@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        customer = User.objects.create_user(
            username="unrelated-customer-api", email="unrelated-customer-api@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=staff)
        with warnings.catch_warnings():
            warnings.simplefilter("error", UnorderedObjectListWarning)
            response = self.client.get(reverse("user-list"))
        self.assertEqual(response.status_code, 200)
        returned = response.data.get("results", response.data)
        returned_ids = {item["id"] for item in returned}
        self.assertEqual(returned_ids, {staff.pk})
        self.assertNotIn(customer.pk, returned_ids)

    def test_hr_can_list_staff_but_not_marketplace_customers(self):
        from django.contrib.auth.models import Group
        hr = User.objects.create_user(
            username="hr-api", email="hr-api@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        colleague = User.objects.create_user(
            username="staff-colleague-api", email="staff-colleague-api@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        customer = User.objects.create_user(
            username="private-customer-api", email="private-customer-api@example.test",
            password="Strong-test-password-123",
        )
        hr.groups.add(Group.objects.create(name="ETG:GROUP:HR"))
        self.client.force_authenticate(user=hr)
        with warnings.catch_warnings():
            warnings.simplefilter("error", UnorderedObjectListWarning)
            response = self.client.get(reverse("user-list"))
        self.assertEqual(response.status_code, 200)
        returned = response.data.get("results", response.data)
        returned_ids = {item["id"] for item in returned}
        self.assertEqual(returned_ids, {hr.pk, colleague.pk})
        self.assertNotIn(customer.pk, returned_ids)

    def test_group_owner_retains_full_user_directory_access(self):
        owner = User.objects.create_superuser(
            username="user-directory-owner", email="user-directory-owner@example.test",
            password="Strong-test-password-123",
        )
        customer = User.objects.create_user(
            username="owner-visible-customer", email="owner-visible-customer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=owner)
        with warnings.catch_warnings():
            warnings.simplefilter("error", UnorderedObjectListWarning)
            response = self.client.get(reverse("user-list"))
        self.assertEqual(response.status_code, 200)
        returned = response.data.get("results", response.data)
        self.assertIn(customer.pk, {item["id"] for item in returned})

from django.core import mail
from django.test import override_settings
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APITestCase


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DEBUG=True)
class CustomerOtpAndQrVerificationTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="qr-customer", email="qr-customer@example.test",
            password="Strong-test-password-123", phone="+256700000001",
        )
        self.client.force_authenticate(user=self.customer)

    def test_email_otp_verification_automatically_issues_customer_qr(self):
        requested = self.client.post(
            "/api/users/verification/request-otp/",
            {"channel": "email"}, format="json",
        )
        self.assertEqual(requested.status_code, 202, requested.data)
        self.assertEqual(len(mail.outbox), 1)
        import re
        code = re.search(r"\b(\d{6})\b", mail.outbox[0].body).group(1)

        confirmed = self.client.post(
            "/api/users/verification/confirm-otp/",
            {"purpose": "verify_email", "code": code}, format="json",
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.assertTrue(confirmed.data["email_verified"])
        self.assertIn("data:image/png;base64,", confirmed.data["customer_qr"]["image"])
        self.assertEqual(self.customer.verification_credentials.count(), 1)
        self.assertIsNotNone(self.customer.verification_credentials.first().token_hash)

    def test_wrong_otp_is_rejected_and_attempts_are_limited(self):
        self.client.post("/api/users/verification/request-otp/", {"channel": "email"}, format="json")
        for _ in range(5):
            response = self.client.post(
                "/api/users/verification/confirm-otp/",
                {"purpose": "verify_email", "code": "000000"}, format="json",
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.customer.verification_credentials.count(), 0)

    def test_sms_channel_fails_closed_until_provider_is_configured(self):
        response = self.client.post(
            "/api/users/verification/request-otp/", {"channel": "sms"}, format="json",
        )
        self.assertEqual(response.status_code, 503)

    def test_only_authorised_division_staff_or_sellers_can_scan_qr_and_revocation_is_enforced(self):
        from django.contrib.auth.models import Group
        from .models import CustomerVerificationCredential
        from .verification import _digest

        raw_token = "secure-random-customer-qr-token"
        credential = CustomerVerificationCredential.objects.create(
            user=self.customer, token_hash=_digest(raw_token),
            token_hint=raw_token[-8:], expires_at=timezone.now() + timedelta(days=1),
        )
        denied = self.client.post(
            "/api/users/verification/qr/verify/",
            {"payload": "ETG-CUSTOMER-V1:" + raw_token}, format="json",
        )
        self.assertEqual(denied.status_code, 403)

        ordinary_staff = User.objects.create_user(
            username="qr-unscoped-staff", email="qr-unscoped-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.client.force_authenticate(user=ordinary_staff)
        unscoped = self.client.post(
            "/api/users/verification/qr/verify/",
            {"payload": "ETG-CUSTOMER-V1:" + raw_token}, format="json",
        )
        self.assertEqual(unscoped.status_code, 403)

        seller = User.objects.create_user(
            username="qr-seller", email="qr-seller@example.test",
            password="Strong-test-password-123", role=User.Role.SELLER,
        )
        from sellers.models import SellerProfile
        SellerProfile.objects.create(
            user=seller, store_name="QR Verified Seller",
            store_slug="qr-verified-seller",
            status=SellerProfile.Status.VERIFIED,
        )
        unverified_seller = User.objects.create_user(
            username="qr-unverified-seller", email="qr-unverified-seller@example.test",
            password="Strong-test-password-123", role=User.Role.SELLER,
        )
        self.client.force_authenticate(user=unverified_seller)
        unverified = self.client.post(
            "/api/users/verification/qr/verify/",
            {"payload": "ETG-CUSTOMER-V1:" + raw_token}, format="json",
        )
        self.assertEqual(unverified.status_code, 403)

        self.client.force_authenticate(user=seller)
        valid = self.client.post(
            "/api/users/verification/qr/verify/",
            {"payload": "ETG-CUSTOMER-V1:" + raw_token}, format="json",
        )
        self.assertEqual(valid.status_code, 200, valid.data)
        self.assertTrue(valid.data["valid"])
        self.assertNotIn(self.customer.email, str(valid.data))

        logistics_staff = User.objects.create_user(
            username="qr-logistics-staff", email="qr-logistics-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        logistics_staff.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:staff"))
        self.client.force_authenticate(user=logistics_staff)
        staff_valid = self.client.post(
            "/api/users/verification/qr/verify/",
            {"payload": "ETG-CUSTOMER-V1:" + raw_token}, format="json",
        )
        self.assertEqual(staff_valid.status_code, 200, staff_valid.data)

        self.client.force_authenticate(user=self.customer)
        self.client.post("/api/users/verification/qr/revoke/", {}, format="json")
        self.client.force_authenticate(user=seller)
        revoked = self.client.post(
            "/api/users/verification/qr/verify/",
            {"payload": "ETG-CUSTOMER-V1:" + raw_token}, format="json",
        )
        self.assertEqual(revoked.status_code, 404)
        credential.refresh_from_db()
        self.assertIsNotNone(credential.revoked_at)

    def test_contact_change_resets_verification_and_revokes_existing_qr(self):
        from .models import CustomerVerificationCredential
        credential = CustomerVerificationCredential.objects.create(
            user=self.customer, token_hash="a" * 64, token_hint="12345678",
            expires_at=timezone.now() + timedelta(days=30),
        )
        self.customer.email_verified = True
        self.customer.phone_verified = True
        self.customer.save(update_fields=["email_verified", "phone_verified"])
        response = self.client.patch(
            f"/api/users/{self.customer.pk}/",
            {"email": "new-qr-customer@example.test"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.customer.refresh_from_db()
        credential.refresh_from_db()
        self.assertFalse(self.customer.email_verified)
        self.assertTrue(self.customer.phone_verified)
        self.assertIsNotNone(credential.revoked_at)

class CustomerSecurityCentrePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="security-centre-user",
            email="security-centre@example.test",
            password="Strong-test-password-123",
        )

    def test_security_centre_requires_login(self):
        response = self.client.get("/account/security/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_authenticated_customer_can_open_security_centre(self):
        self.client.force_login(self.user)
        response = self.client.get("/account/security/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Customer Security Centre")
        self.assertContains(response, "Verify email or phone")
        self.assertContains(response, "Generate / refresh QR")


class EtgDivisionAccessControlTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        self.owner = User.objects.create_superuser(
            username="etg-owner", email="etg-owner@example.test",
            password="Strong-test-password-123",
        )
        self.staff = User.objects.create_user(
            username="division-staff", email="division-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.customer = User.objects.create_user(
            username="division-customer", email="division-customer@example.test",
            password="Strong-test-password-123",
        )
        self.group = Group.objects.create(name="ETG:DIVISION:finance:staff")

    def test_scoped_roles_respect_hierarchy_and_division_boundaries(self):
        from .access_control import has_division_access
        self.staff.groups.add(self.group)
        self.assertTrue(has_division_access(self.staff, "finance", "viewer"))
        self.assertTrue(has_division_access(self.staff, "finance", "staff"))
        self.assertFalse(has_division_access(self.staff, "finance", "supervisor"))
        self.assertFalse(has_division_access(self.staff, "shopping", "viewer"))
        self.assertFalse(has_division_access(self.customer, "finance", "viewer"))
        self.assertTrue(has_division_access(self.owner, "finance", "owner"))
        self.assertFalse(has_division_access(self.staff, "unknown-division", "viewer"))

    def test_owner_only_access_centre_and_audited_grant_revoke(self):
        from users.models import ETGAccessControlEvent
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/business-os/access-control/").status_code, 403)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get("/business-os/access-control/").status_code, 403)
        self.client.force_login(self.owner)
        response = self.client.get("/business-os/access-control/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Division Access Control")
        granted = self.client.post("/business-os/access-control/", {
            "action": "grant", "user_id": self.staff.pk,
            "division": "finance", "role": "supervisor",
        })
        self.assertRedirects(granted, "/business-os/access-control/")
        self.assertTrue(self.staff.groups.filter(name="ETG:DIVISION:finance:supervisor").exists())
        revoked = self.client.post("/business-os/access-control/", {
            "action": "revoke", "user_id": self.staff.pk,
            "division": "finance", "role": "supervisor",
        })
        self.assertRedirects(revoked, "/business-os/access-control/")
        self.assertFalse(self.staff.groups.filter(name="ETG:DIVISION:finance:supervisor").exists())
        self.assertEqual(ETGAccessControlEvent.objects.filter(
            actor=self.owner, target=self.staff,
            action__in=(ETGAccessControlEvent.Action.DIVISION_GRANTED, ETGAccessControlEvent.Action.DIVISION_REVOKED),
        ).count(), 2)

    def test_owner_cannot_assign_access_to_customer_or_invalid_division(self):
        self.client.force_login(self.owner)
        denied = self.client.post("/business-os/access-control/", {
            "action": "grant", "user_id": self.customer.pk,
            "division": "finance", "role": "owner",
        })
        self.assertRedirects(denied, "/business-os/access-control/")
        invalid = self.client.post("/business-os/access-control/", {
            "action": "grant", "user_id": self.staff.pk,
            "division": "not-a-division", "role": "owner",
        })
        self.assertRedirects(invalid, "/business-os/access-control/")
        self.assertFalse(self.staff.groups.exists())

    def test_global_admin_group_is_scoped_to_active_staff(self):
        from django.contrib.auth.models import Group
        from .access_control import GLOBAL_ADMIN_GROUP, has_division_access
        global_group = Group.objects.create(name=GLOBAL_ADMIN_GROUP)
        self.staff.groups.add(global_group)
        self.assertTrue(has_division_access(self.staff, "research", "supervisor"))
        self.customer.groups.add(global_group)
        self.assertFalse(has_division_access(self.customer, "research", "viewer"))



class PublicRegistrationPrivilegeBoundaryTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_public_registration_always_creates_a_marketplace_customer(self):
        response = self.client.post(
            "/api/users/register/",
            {
                "email": "new-customer@example.test",
                "password": "Strong-test-password-123",
                "name": "New Customer",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        account = User.objects.get(email="new-customer@example.test")
        self.assertEqual(account.role, User.Role.CUSTOMER)
        self.assertFalse(account.is_staff)
        self.assertFalse(account.is_superuser)

    def test_public_registration_does_not_create_staff_for_admin_role_input(self):
        response = self.client.post(
            "/api/users/register/",
            {
                "email": "attempted-admin@example.test",
                "password": "Strong-test-password-123",
                "role": User.Role.ADMIN,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        account = User.objects.get(email="attempted-admin@example.test")
        self.assertEqual(account.role, User.Role.CUSTOMER)
        self.assertFalse(account.is_staff)


class ETGCybersecurityOperationsCentreTests(TestCase):
    def setUp(self):
        from datetime import timedelta
        from django.contrib.auth.models import Group
        from django.utils import timezone
        from users.models import ETGAccessControlEvent, ETGStaffInvitation

        User = get_user_model()
        self.viewer = User.objects.create_user(
            username="cyber-viewer", email="cyber-viewer@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.supervisor = User.objects.create_user(
            username="cyber-supervisor", email="cyber-supervisor@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.owner = User.objects.create_user(
            username="cyber-audit-owner", email="cyber-owner@example.test",
            password="Strong-test-password-123", is_staff=True, is_superuser=True,
        )
        self.target = User.objects.create_user(
            username="audited-staff-member", email="private-staff@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        viewer_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:cybersecurity:viewer")
        supervisor_group, _ = Group.objects.get_or_create(name="ETG:DIVISION:cybersecurity:supervisor")
        self.viewer.groups.add(viewer_group)
        self.supervisor.groups.add(supervisor_group)

        ETGAccessControlEvent.objects.create(
            actor=self.owner, target=self.target,
            action=ETGAccessControlEvent.Action.DIVISION_GRANTED,
            division="finance", role="supervisor",
            note="Approved access review.",
        )
        ETGStaffInvitation.objects.create(
            email="invitee-private@example.test",
            token_hash="a" * 64,
            division="finance", role="staff", invited_by=self.owner,
            expires_at=timezone.now() + timedelta(days=3),
        )

    def test_cybersecurity_centre_requires_division_scope(self):
        unscoped = get_user_model().objects.create_user(
            username="unscoped-cyber-user", password="Strong-test-password-123",
            is_staff=True,
        )
        self.client.force_login(unscoped)
        self.assertEqual(self.client.get("/business-os/cybersecurity/").status_code, 403)

    def test_anonymous_user_is_redirected_to_etg_login(self):
        response = self.client.get("/business-os/cybersecurity/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/etg/login/", response.url)

    def test_viewer_sees_aggregate_metrics_but_not_personnel_event_details(self):
        self.client.force_login(self.viewer)
        response = self.client.get("/business-os/cybersecurity/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["metrics"]["active_staff"], 4)
        self.assertEqual(response.context["metrics"]["pending_invitations"], 1)
        self.assertEqual(response.context["metrics"]["invitations_expiring_7d"], 1)
        self.assertFalse(response.context["can_review_events"])
        self.assertNotContains(response, "audited-staff-member")
        self.assertNotContains(response, "private-staff@example.test")
        self.assertNotContains(response, "invitee-private@example.test")
        self.assertNotContains(response, "a" * 64)
        self.assertTrue(response.has_header("Cache-Control"))

    def test_supervisor_can_review_audited_access_events_without_secret_material(self):
        self.client.force_login(self.supervisor)
        response = self.client.get("/business-os/cybersecurity/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_review_events"])
        self.assertContains(response, "Division access granted")
        self.assertContains(response, "cyber-audit-owner")
        self.assertContains(response, "audited-staff-member")
        self.assertContains(response, "finance")
        self.assertNotContains(response, "private-staff@example.test")
        self.assertNotContains(response, "invitee-private@example.test")
        self.assertNotContains(response, "a" * 64)


class PublicRegistrationRateLimitTests(APITestCase):
    def test_public_registration_is_limited_per_client(self):
        from django.core.cache import cache
        cache.clear()
        responses = []
        for index in range(6):
            responses.append(self.client.post(
                "/api/users/register/",
                {
                    "email": f"rate-limited-{index}@example.test",
                    "password": "Strong-test-password-123",
                    "name": "Rate Limit Test",
                },
                format="json",
            ))
        self.assertEqual([item.status_code for item in responses[:5]], [201] * 5)
        self.assertEqual(responses[5].status_code, 429)
        cache.clear()

    def test_login_rejects_non_text_credentials_without_server_error(self):
        response = self.client.post(
            "/api/users/login/",
            {"identifier": {"unexpected": "object"}, "password": ["not", "text"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class SharedCacheConfigurationTests(TestCase):
    def test_local_development_uses_locmem_cache_without_redis_url(self):
        from config.cache import build_cache_settings
        config = build_cache_settings("")
        self.assertEqual(
            config["default"]["BACKEND"],
            "django.core.cache.backends.locmem.LocMemCache",
        )

    def test_redis_url_selects_django_shared_redis_cache(self):
        from config.cache import build_cache_settings
        config = build_cache_settings("rediss://cache.example.test:6380/0")
        self.assertEqual(
            config["default"]["BACKEND"],
            "django.core.cache.backends.redis.RedisCache",
        )
        self.assertEqual(
            config["default"]["LOCATION"],
            "rediss://cache.example.test:6380/0",
        )
        self.assertEqual(config["default"]["KEY_PREFIX"], "etg")

    def test_invalid_cache_url_is_rejected(self):
        from config.cache import build_cache_settings
        with self.assertRaises(ValueError):
            build_cache_settings("https://not-a-redis-cache.example.test")
