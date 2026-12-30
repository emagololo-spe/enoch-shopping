from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import SellerProfile


User = get_user_model()


class SellerProfileSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="seller-one",
            email="seller-one@example.test",
            password="test-password-123",
        )
        self.client.force_authenticate(self.user)

    def test_new_seller_cannot_self_verify_or_set_commission(self):
        response = self.client.post(
            "/api/sellers/",
            {
                "store_name": "Pending Store",
                "store_slug": "pending-store",
                "status": SellerProfile.Status.VERIFIED,
                "commission_rate": "0.00",
                "commission_agreement_approved": True,
                "commission_agreement_reference": "FAKE-SELLER-REFERENCE",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        seller = SellerProfile.objects.get(user=self.user)
        self.assertEqual(seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(str(seller.commission_rate), "5.00")
        self.assertFalse(seller.commission_agreement_approved)

    def test_seller_cannot_change_verification_or_commission(self):
        seller = SellerProfile.objects.create(
            user=self.user,
            store_name="My Store",
            store_slug="my-store",
        )
        response = self.client.patch(
            f"/api/sellers/{seller.pk}/",
            {
                "status": SellerProfile.Status.VERIFIED,
                "commission_rate": "0.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        seller.refresh_from_db()
        self.assertEqual(seller.status, SellerProfile.Status.PENDING)
        self.assertEqual(str(seller.commission_rate), "5.00")

    def test_seller_cannot_edit_another_sellers_profile(self):
        other = User.objects.create_user(
            username="seller-two",
            email="seller-two@example.test",
            password="test-password-123",
        )
        seller = SellerProfile.objects.create(
            user=other,
            store_name="Other Store",
            store_slug="other-store",
        )
        response = self.client.patch(
            f"/api/sellers/{seller.pk}/",
            {"description": "Hijacked"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        seller.refresh_from_db()
        self.assertEqual(seller.description, "")


class SellerDashboardMetricsTests(APITestCase):
    def setUp(self):
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem

        self.user = User.objects.create_user(
            username="dashboard-seller",
            email="dashboard-seller@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.user, store_name="Dashboard Store", store_slug="dashboard-store"
        )
        category = Category.objects.create(name="Dashboard Goods", slug="dashboard-goods")
        self.product = Product.objects.create(
            name="Dashboard item", slug="dashboard-item", category=category,
            seller=self.seller, sku="DASHBOARD-ITEM-001", price="100.00",
            currency="UGX", stock_quantity=10, status=Product.Status.ACTIVE,
        )
        buyer = User.objects.create_user(username="dashboard-buyer")
        self.paid_order = Order.objects.create(
            user=buyer, status=Order.Status.PAID, currency="UGX",
            subtotal="300.00", total="300.00",
        )
        OrderItem.objects.create(
            order=self.paid_order, product=self.product, product_name=self.product.name,
            seller_name=self.seller.store_name, unit_price="100.00", quantity=3,
        )
        cancelled = Order.objects.create(
            user=buyer, status=Order.Status.CANCELLED, currency="UGX",
            subtotal="500.00", total="500.00",
        )
        OrderItem.objects.create(
            order=cancelled, product=self.product, product_name=self.product.name,
            seller_name=self.seller.store_name, unit_price="250.00", quantity=2,
        )

    def test_revenue_snapshot_multiplies_quantity_and_excludes_cancelled_orders(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/sellers/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["metrics"]["revenue_snapshot"], "300")



class SellerPayoutModelInvariantTests(APITestCase):
    def setUp(self):
        from .models import SellerPayout
        self.user = User.objects.create_user(username="payout-invariant-seller")
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Payout Invariant Store",
            store_slug="payout-invariant-store",
        )
        self.SellerPayout = SellerPayout

    def test_zero_or_negative_payout_amount_is_rejected(self):
        for amount in ("0.00", "-1.00"):
            with self.subTest(amount=amount):
                payout = self.SellerPayout(
                    seller=self.seller, amount=amount, currency="UGX",
                    idempotency_key=f"invalid-amount-{amount}",
                )
                with self.assertRaises(ValueError):
                    payout.save()
        self.assertEqual(self.SellerPayout.objects.count(), 0)

    def test_non_finite_payout_amount_is_rejected(self):
        payout = self.SellerPayout(
            seller=self.seller, amount="NaN", currency="UGX",
            idempotency_key="invalid-amount-nan",
        )
        with self.assertRaises(ValueError):
            payout.save()

    def test_payout_currency_must_be_uppercase_ascii_alpha_three_letters(self):
        for currency in ("ugx", "US", "U1X", "€€€"):
            with self.subTest(currency=currency):
                payout = self.SellerPayout(
                    seller=self.seller, amount="100.00", currency=currency,
                    idempotency_key=f"invalid-currency-{len(currency)}-{ord(currency[0])}",
                )
                with self.assertRaises(ValueError):
                    payout.save()
        self.assertEqual(self.SellerPayout.objects.count(), 0)



class SellerPayoutRequestValidationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="payout-api-validation")
        self.client.force_authenticate(self.user)
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Payout API Validation Store",
            store_slug="payout-api-validation-store",
        )

    def post_payout(self, amount, currency="UGX"):
        return self.client.post(
            "/api/sellers/payouts/",
            {"amount": amount, "currency": currency},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"payout-validation-{amount}-{currency}",
        )

    def test_non_finite_amounts_are_rejected_without_server_error(self):
        for amount in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(amount=amount):
                response = self.post_payout(amount)
                self.assertEqual(response.status_code, 400)
                self.assertIn("finite positive", response.data["detail"])

    def test_currency_must_be_uppercase_ascii_alpha_code(self):
        for currency in ("ugx", "US", "U1X", "€€€"):
            with self.subTest(currency=currency):
                response = self.post_payout("100.00", currency)
                self.assertEqual(response.status_code, 400)
                self.assertIn("uppercase three-letter", response.data["detail"])


    def test_idempotent_retry_does_not_normalize_lowercase_currency(self):
        from .models import SellerPayout
        SellerPayout.objects.create(
            seller=self.seller, amount="100.00", currency="UGX",
            idempotency_key="payout-replay-currency-check",
        )
        response = self.client.post(
            "/api/sellers/payouts/",
            {"amount": "100.00", "currency": "ugx"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="payout-replay-currency-check",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("uppercase three-letter", response.data["detail"])



class SellerPayoutAuditEventTests(APITestCase):
    def setUp(self):
        from .models import SellerPayout, SellerPayoutEvent

        self.user = User.objects.create_user(username="payout-audit-owner")
        self.client.force_authenticate(self.user)
        self.seller = SellerProfile.objects.create(
            user=self.user,
            store_name="Payout Audit Store",
            store_slug="payout-audit-store",
        )
        self.payout = SellerPayout.objects.create(
            seller=self.seller,
            amount="25.00",
            currency="UGX",
            idempotency_key="payout-audit-test-key",
        )
        self.event = SellerPayoutEvent.objects.create(
            payout=self.payout,
            event_type=SellerPayoutEvent.EventType.REQUESTED,
            new_status=SellerPayout.Status.PENDING,
            actor=self.user,
            note="Seller payout request submitted.",
        )

    def test_audit_events_are_immutable_and_cannot_be_deleted(self):
        from .models import SellerPayoutEvent

        self.event.note = "Altered history"
        with self.assertRaises(ValueError):
            self.event.save()
        with self.assertRaises(ValueError):
            self.event.delete()
        self.assertEqual(SellerPayoutEvent.objects.get(pk=self.event.pk).note,
                         "Seller payout request submitted.")

    def test_seller_can_view_only_their_own_payout_event_history(self):
        response = self.client.get("/api/sellers/payouts/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        events = response.data[0]["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_type"], "requested")
        self.assertEqual(events[0]["new_status"], "pending")
        self.assertEqual(events[0]["actor"], self.user.pk)

    def test_status_change_event_requires_distinct_statuses(self):
        from .models import SellerPayoutEvent

        event = SellerPayoutEvent(
            payout=self.payout,
            event_type=SellerPayoutEvent.EventType.STATUS_CHANGED,
            previous_status="pending",
            new_status="pending",
            actor=self.user,
        )
        with self.assertRaises(ValueError):
            event.save()


class ShoppingDivisionSellerProfileGovernanceTests(APITestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        self.Group = Group
        self.division_group_name = division_group_name
        self.staff = User.objects.create_user(
            username="seller-admin-staff",
            email="seller-admin-staff@example.test",
            is_staff=True,
        )
        self.owner = User.objects.create_user(
            username="seller-profile-owner",
            email="seller-profile-owner@example.test",
        )
        self.seller = SellerProfile.objects.create(
            user=self.owner, store_name="Governance Store", store_slug="governance-store",
        )

    def grant(self, role):
        group, _ = self.Group.objects.get_or_create(
            name=self.division_group_name("shopping", role)
        )
        self.staff.groups.add(group)

    def test_unscoped_staff_cannot_edit_seller_profile(self):
        self.client.force_authenticate(self.staff)
        response = self.client.patch(
            f"/api/sellers/{self.seller.pk}/", {"description": "Changed by unscoped staff"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_shopping_viewer_is_read_only_for_seller_profiles(self):
        self.grant("viewer")
        self.client.force_authenticate(self.staff)
        response = self.client.patch(
            f"/api/sellers/{self.seller.pk}/", {"description": "Changed by viewer"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_shopping_supervisor_can_update_operational_seller_profile_fields(self):
        self.grant("supervisor")
        self.client.force_authenticate(self.staff)
        response = self.client.patch(
            f"/api/sellers/{self.seller.pk}/", {"description": "Reviewed by Shopping"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.description, "Reviewed by Shopping")



class SellerPayoutAdminGovernanceTests(APITestCase):
    def setUp(self):
        from django.contrib import admin
        from django.contrib.auth.models import Group
        from django.test import RequestFactory
        from users.access_control import division_group_name
        from .admin import SellerPayoutAdmin, SellerPayoutEventAdmin
        from .models import SellerPayout, SellerPayoutEvent

        self.factory = RequestFactory()
        self.site = admin.site
        self.payout_admin = SellerPayoutAdmin(SellerPayout, self.site)
        self.event_admin = SellerPayoutEventAdmin(SellerPayoutEvent, self.site)
        self.viewer = User.objects.create_user(
            username="payout-finance-viewer", email="payout-finance-viewer@example.test",
            is_staff=True,
        )
        self.supervisor = User.objects.create_user(
            username="payout-finance-supervisor", email="payout-finance-supervisor@example.test",
            is_staff=True,
        )
        self.unscoped = User.objects.create_user(
            username="payout-unscoped-staff", email="payout-unscoped-staff@example.test",
            is_staff=True,
        )
        viewer_group, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "viewer")
        )
        supervisor_group, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "supervisor")
        )
        self.viewer.groups.add(viewer_group)
        self.supervisor.groups.add(supervisor_group)

    def request_for(self, user):
        request = self.factory.get("/admin/sellers/sellerpayout/")
        request.user = user
        return request

    def test_unscoped_staff_cannot_access_payout_admin(self):
        request = self.request_for(self.unscoped)
        self.assertFalse(self.payout_admin.has_module_permission(request))
        self.assertFalse(self.payout_admin.has_view_permission(request))
        self.assertFalse(self.payout_admin.has_change_permission(request))

    def test_finance_viewer_can_view_but_not_change_payouts(self):
        request = self.request_for(self.viewer)
        self.assertTrue(self.payout_admin.has_module_permission(request))
        self.assertTrue(self.payout_admin.has_view_permission(request))
        self.assertFalse(self.payout_admin.has_change_permission(request))
        self.assertFalse(self.payout_admin.has_add_permission(request))
        self.assertFalse(self.payout_admin.has_delete_permission(request))
        self.assertTrue(self.event_admin.has_view_permission(request))
        self.assertFalse(self.event_admin.has_add_permission(request))

    def test_finance_supervisor_can_manage_but_not_create_or_delete_payouts(self):
        request = self.request_for(self.supervisor)
        self.assertTrue(self.payout_admin.has_change_permission(request))
        self.assertFalse(self.payout_admin.has_add_permission(request))
        self.assertFalse(self.payout_admin.has_delete_permission(request))
        self.assertTrue(self.event_admin.has_view_permission(request))
        self.assertFalse(self.event_admin.has_change_permission(request))


class SellerStoreLocationTests(APITestCase):
    def setUp(self):
        self.seller_user = User.objects.create_user(
            username="gps-seller", email="gps-seller@example.test",
            password="test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="GPS Store", store_slug="gps-store",
        )

    def test_seller_can_submit_store_address_and_coordinates(self):
        self.client.force_authenticate(self.seller_user)
        response = self.client.patch(
            f"/api/sellers/{self.seller.pk}/",
            {
                "store_address": "Nabiganda, Butaleja, Uganda",
                "store_latitude": "0.932100",
                "store_longitude": "33.950200",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.seller.refresh_from_db()
        self.assertEqual(str(self.seller.store_latitude), "0.932100")
        self.assertFalse(self.seller.store_location_verified)

    def test_seller_cannot_self_verify_store_location(self):
        self.client.force_authenticate(self.seller_user)
        response = self.client.patch(
            f"/api/sellers/{self.seller.pk}/",
            {
                "store_address": "Nabiganda, Butaleja, Uganda",
                "store_latitude": "0.932100",
                "store_longitude": "33.950200",
                "store_location_verified": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.store_location_verified)

    def test_supervisor_can_verify_submitted_store_location_and_audit_it(self):
        from django.contrib.admin.models import LogEntry
        owner = User.objects.create_superuser(
            username="gps-owner", email="gps-owner@example.test",
            password="test-password-123",
        )
        self.seller.store_address = "Nabiganda, Butaleja, Uganda"
        self.seller.store_latitude = "0.932100"
        self.seller.store_longitude = "33.950200"
        self.seller.save()
        self.client.force_authenticate(owner)
        response = self.client.post(f"/api/sellers/{self.seller.pk}/verify-store-location/")
        self.assertEqual(response.status_code, 200)
        self.seller.refresh_from_db()
        self.assertTrue(self.seller.store_location_verified)
        self.assertEqual(self.seller.store_location_verified_by, owner)
        self.assertTrue(LogEntry.objects.filter(
            object_id=str(self.seller.pk),
            change_message__contains="Verified seller store",
        ).exists())

    def test_logistics_supervisor_can_verify_store_location(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        staff = User.objects.create_user(
            username="gps-logistics-supervisor", is_staff=True,
        )
        staff.groups.add(Group.objects.create(
            name=division_group_name("logistics", "supervisor")
        ))
        self.seller.store_address = "Nabiganda, Butaleja, Uganda"
        self.seller.store_latitude = "0.932100"
        self.seller.store_longitude = "33.950200"
        self.seller.save()
        self.client.force_authenticate(staff)
        response = self.client.post(f"/api/sellers/{self.seller.pk}/verify-store-location/")
        self.assertEqual(response.status_code, 200)

    def test_location_change_invalidates_previous_verification(self):
        from django.utils import timezone
        owner = User.objects.create_superuser(
            username="gps-owner-change", email="gps-owner-change@example.test",
            password="test-password-123",
        )
        self.seller.store_address = "Nabiganda, Butaleja, Uganda"
        self.seller.store_latitude = "0.932100"
        self.seller.store_longitude = "33.950200"
        self.seller.save()
        self.seller.store_location_verified = True
        self.seller.store_location_verified_at = timezone.now()
        self.seller.store_location_verified_by = owner
        self.seller.save()
        self.seller.store_latitude = "0.940000"
        self.seller.save()
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.store_location_verified)
        self.assertIsNone(self.seller.store_location_verified_at)
        self.assertIsNone(self.seller.store_location_verified_by)


class SellerStoreLocationPrivacyTests(APITestCase):
    def setUp(self):
        self.seller_user = User.objects.create_user(username="private-gps-seller", email="private-gps-seller@example.test")
        self.other_user = User.objects.create_user(username="private-gps-other", email="private-gps-other@example.test")
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Private GPS Store", store_slug="private-gps-store",
            store_address="Private collection point",
            store_latitude="0.932100", store_longitude="33.950200",
            status=SellerProfile.Status.VERIFIED,
        )

    def test_public_seller_profile_does_not_expose_store_coordinates(self):
        response = self.client.get(f"/api/sellers/{self.seller.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("store_latitude", response.data)
        self.assertNotIn("store_longitude", response.data)
        self.assertNotIn("store_address", response.data)

    def test_only_seller_owner_can_read_private_store_location(self):
        self.client.force_authenticate(self.other_user)
        response = self.client.get(f"/api/sellers/{self.seller.pk}/store-location/")
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.seller_user)
        response = self.client.get(f"/api/sellers/{self.seller.pk}/store-location/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["store_latitude"], "0.932100")


class SellerCommissionPrivacyTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="commission-private-owner",
            email="commission-private-owner@example.test",
            password="Strong-test-password-123",
        )
        self.viewer = User.objects.create_user(
            username="commission-public-viewer",
            email="commission-public-viewer@example.test",
            password="Strong-test-password-123",
        )
        self.seller = SellerProfile.objects.create(
            user=self.owner,
            store_name="Private Commission Store",
            store_slug="private-commission-store",
            status=SellerProfile.Status.VERIFIED,
            commission_rate="7.50",
            commission_agreement_reference="PRIVATE-AGREEMENT-REF",
            commission_agreement_approved=True,
        )

    def test_public_seller_profile_does_not_disclose_negotiated_commission_terms(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get(f"/api/sellers/{self.seller.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["commission_rate"])
        self.assertIsNone(response.data["commission_agreement_reference"])
        self.assertIsNone(response.data["commission_agreement_approved"])

    def test_seller_can_view_own_negotiated_commission_terms(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(f"/api/sellers/{self.seller.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["commission_rate"], "7.50")
        self.assertEqual(
            response.data["commission_agreement_reference"],
            "PRIVATE-AGREEMENT-REF",
        )
        self.assertTrue(response.data["commission_agreement_approved"])


    def test_finance_viewer_can_review_commission_terms(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name

        finance_viewer = User.objects.create_user(
            username="commission-finance-viewer",
            email="commission-finance-viewer@example.test",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "viewer")
        )
        finance_viewer.groups.add(group)
        self.client.force_authenticate(finance_viewer)

        response = self.client.get(f"/api/sellers/{self.seller.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["commission_rate"], "7.50")
        self.assertEqual(
            response.data["commission_agreement_reference"],
            "PRIVATE-AGREEMENT-REF",
        )

    def test_unrelated_shopping_viewer_cannot_see_private_commission_terms(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name

        shopping_viewer = User.objects.create_user(
            username="commission-shopping-viewer",
            email="commission-shopping-viewer@example.test",
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(
            name=division_group_name("shopping", "viewer")
        )
        shopping_viewer.groups.add(group)
        self.client.force_authenticate(shopping_viewer)

        response = self.client.get(f"/api/sellers/{self.seller.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["commission_rate"])
        self.assertIsNone(response.data["commission_agreement_reference"])
