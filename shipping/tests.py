from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.pagination import UnorderedObjectListWarning
import warnings


def grant_division_access(user, division, role="supervisor"):
    from django.contrib.auth.models import Group
    from users.access_control import division_group_name
    group, _created = Group.objects.get_or_create(name=division_group_name(division, role))
    user.groups.add(group)


class ShippingEndpointPermissionTests(APITestCase):
    def test_shipping_zones_remain_public_read_only_data(self):
        response = self.client.get("/api/shipping/zones/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_customer_shipments_require_authentication(self):
        response = self.client.get("/api/shipping/shipments/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_public_tracking_route_remains_available_without_login(self):
        response = self.client.get("/api/shipping/track/UNKNOWN-TRACKING-CODE/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["detail"], "Tracking number not found.")



class PublicTrackingPrivacyTests(APITestCase):
    def test_public_tracking_never_exposes_customer_address_or_precise_location(self):
        from datetime import date
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment, ShipmentLocation, ShipmentEvent

        customer = get_user_model().objects.create_user(username="tracking-customer")
        order = Order.objects.create(
            user=customer,
            shipping_address="Private Home Address, Kampala",
            shipping_country="Uganda",
        )
        shipment = Shipment.objects.create(
            order=order,
            tracking_number="ETG-PRIVACY-001",
            destination_address="Private Home Address, Kampala",
            destination_latitude=0.3476,
            destination_longitude=32.5825,
            current_latitude=0.3477,
            current_longitude=32.5826,
            estimated_delivery=date(2026, 12, 30),
        )
        ShipmentLocation.objects.create(
            shipment=shipment,
            latitude=0.3477,
            longitude=32.5826,
            address="Private delivery gate",
            status=Shipment.Status.IN_TRANSIT,
            status_note="Customer is waiting at the gate",
        )
        ShipmentEvent.objects.create(
            shipment=shipment,
            event_type=ShipmentEvent.EventType.ARRIVAL,
            title="Arrived at local hub",
            description="Courier called customer at private number",
            location="Private local address",
            latitude=0.3477,
            longitude=32.5826,
        )

        response = self.client.get("/api/shipping/track/ETG-PRIVACY-001/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], Shipment.Status.PENDING)
        self.assertNotIn("address", response.data)
        self.assertNotIn("current_latitude", response.data)
        self.assertNotIn("current_longitude", response.data)
        self.assertNotIn("destination_address", response.data)
        self.assertNotIn("destination_latitude", response.data)
        self.assertNotIn("destination_longitude", response.data)
        self.assertNotIn("locations", response.data)
        self.assertNotIn("description", response.data["events"][0])
        self.assertNotIn("location", response.data["events"][0])
        self.assertNotIn("latitude", response.data["events"][0])
        self.assertNotIn("longitude", response.data["events"][0])
        self.assertNotIn("Private Home Address", str(response.data))
        self.assertNotIn("Private delivery gate", str(response.data))


class ShipmentVerificationInputValidationTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment

        User = get_user_model()
        self.customer = User.objects.create_user(
            username="verification-input-customer",
            email="verification-input@example.test",
        )
        self.staff = User.objects.create_user(
            username="verification-input-staff",
            email="verification-staff@example.test",
            is_staff=True,
        )
        grant_division_access(self.staff, "logistics", "supervisor")
        self.order = Order.objects.create(
            user=self.customer,
            payment_method="cash_on_delivery",
            status=Order.Status.PENDING,
            shipping_address="Private customer address",
        )
        self.shipment = Shipment.objects.create(order=self.order)
        self.client.force_authenticate(self.staff)

    def test_verification_request_rejects_non_text_purpose_without_creating_challenge(self):
        from .models import ShipmentVerificationChallenge

        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/verification/request/",
            {"purpose": ["delivery"]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(ShipmentVerificationChallenge.objects.filter(shipment=self.shipment).exists())

    def test_verification_confirmation_rejects_malformed_challenge_id(self):
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/verification/confirm/",
            {"challenge_id": ["1"], "code": "123456", "qr_token": "opaque-token"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_verification_confirmation_rejects_non_ascii_otp_digits(self):
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/verification/confirm/",
            {"challenge_id": 1, "code": "１２３４５６", "qr_token": "opaque-token"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_verification_confirmation_rejects_non_text_credentials(self):
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/verification/confirm/",
            {"challenge_id": 1, "code": ["123456"], "qr_token": {"token": "x"}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class ShipmentFulfilmentStateMachineTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment

        User = get_user_model()
        self.customer = User.objects.create_user(username="fulfilment-customer", email="fulfilment-customer@example.test")
        self.staff = User.objects.create_user(username="fulfilment-staff", email="fulfilment-staff@example.test", is_staff=True)
        grant_division_access(self.staff, "logistics", "supervisor")
        self.order = Order.objects.create(
            user=self.customer,
            payment_method="cash_on_delivery",
            status=Order.Status.PENDING,
            shipping_address="Private customer address",
        )
        self.shipment = Shipment.objects.create(order=self.order)
        self.client.force_authenticate(self.staff)

    def transition(self, new_status):
        return self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/transition/",
            {"status": new_status, "note": "Operational handoff", **({"delivery_proof": {"recipient_name": "Test Recipient", "method": "recipient", "delivery_note": "Handed over in person."}} if new_status == "delivered" else {})},
            format="json",
        )

    def test_staff_must_follow_legal_fulfilment_transitions_and_order_syncs(self):
        from orders.models import Order
        from .models import Shipment, ShipmentEvent

        self.assertEqual(self.transition(Shipment.Status.PICKED_UP).status_code, 409)
        self.assertEqual(self.transition(Shipment.Status.PROCESSING).status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PROCESSING)

        self.assertEqual(self.transition(Shipment.Status.PICKED_UP).status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.SHIPPED)

        self.assertEqual(self.transition(Shipment.Status.IN_TRANSIT).status_code, 200)
        self.assertEqual(self.transition(Shipment.Status.OUT_FOR_DELIVERY).status_code, 200)

        # Delivery proof alone must not bypass the shipment-bound QR + OTP checkpoint.
        blocked = self.transition(Shipment.Status.DELIVERED)
        self.assertEqual(blocked.status_code, 409, blocked.data)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.OUT_FOR_DELIVERY)

        from django.utils import timezone
        from .models import ShipmentVerificationChallenge, ShipmentVerificationEvent
        challenge = ShipmentVerificationChallenge.objects.create(
            shipment=self.shipment,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            code_hash="test-only-consumed-challenge",
            issued_by=self.staff,
            expires_at=timezone.now(),
            consumed_at=timezone.now(),
        )
        ShipmentVerificationEvent.objects.create(
            challenge=challenge,
            actor=self.staff,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            result="verified",
            detail="Customer QR and shipment OTP both verified.",
        )
        response = self.transition(Shipment.Status.DELIVERED)
        self.assertEqual(response.status_code, 200, response.data)

        self.order.refresh_from_db()
        self.shipment.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERED)
        self.assertEqual(self.shipment.status, Shipment.Status.DELIVERED)
        self.assertIsNotNone(self.shipment.actual_delivery_date)
        self.assertEqual(
            self.shipment.events.filter(actor=self.staff).count(), 5
        )
        self.assertEqual(
            self.shipment.events.filter(
                event_type=ShipmentEvent.EventType.DELIVERED
            ).count(), 1
        )

    def test_transition_rejects_non_text_status_without_changing_shipment(self):
        from .models import Shipment

        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/transition/",
            {"status": ["processing"], "note": "Operational handoff"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_transition_rejects_control_characters_in_staff_note(self):
        from .models import Shipment

        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/transition/",
            {"status": Shipment.Status.PROCESSING, "note": "handoff" + chr(0) + "record"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_customer_receives_safe_notification_for_each_shipping_milestone(self):
        from .models import Shipment
        from notifications.models import Notification

        for new_status in (
            Shipment.Status.PROCESSING,
            Shipment.Status.PICKED_UP,
            Shipment.Status.IN_TRANSIT,
            Shipment.Status.OUT_FOR_DELIVERY,
        ):
            response = self.transition(new_status)
            self.assertEqual(response.status_code, 200, response.data)

        updates = Notification.objects.filter(
            user=self.customer,
            notification_type="shipment",
            related_type="shipment",
            related_id=self.shipment.pk,
        ).order_by("created_at")
        self.assertEqual(updates.count(), 4)
        self.assertIn("being prepared", updates[0].message)
        self.assertIn("on the way", updates[2].title)
        self.assertNotIn("Private customer address", " ".join(item.message for item in updates))
        self.assertNotIn("Operational handoff", " ".join(item.message for item in updates))

    def test_stale_delivery_verification_cannot_complete_shipment(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import (
            Shipment, ShipmentVerificationChallenge, ShipmentVerificationEvent,
        )
        from shipping.services import transition_shipment
        self.transition(Shipment.Status.PROCESSING)
        self.transition(Shipment.Status.PICKED_UP)
        self.transition(Shipment.Status.IN_TRANSIT)
        self.transition(Shipment.Status.OUT_FOR_DELIVERY)
        now = timezone.now()
        challenge = ShipmentVerificationChallenge.objects.create(
            shipment=self.shipment,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            code_hash="c" * 64,
            issued_by=self.staff,
            expires_at=now - timedelta(minutes=20),
            consumed_at=now - timedelta(minutes=20),
        )
        event = ShipmentVerificationEvent.objects.create(
            challenge=challenge, actor=self.staff,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            result="verified", detail="Previously verified customer.",
        )
        ShipmentVerificationEvent.objects.filter(pk=event.pk).update(
            created_at=now - timedelta(minutes=20)
        )
        with self.assertRaisesMessage(ValueError, "must be verified"):
            transition_shipment(
                self.shipment.pk, Shipment.Status.DELIVERED, self.staff,
                delivery_proof={"recipient_name": "Test Recipient", "method": "recipient"},
            )
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.OUT_FOR_DELIVERY)

    def test_customer_cannot_transition_shipment(self):
        from .models import Shipment

        self.client.force_authenticate(self.customer)
        response = self.transition(Shipment.Status.PROCESSING)
        self.assertEqual(response.status_code, 403)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_location_update_cannot_skip_fulfilment_transitions(self):
        from .models import Shipment

        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/update-location/",
            {
                "latitude": 0.3476,
                "longitude": 32.5825,
                "status": Shipment.Status.DELIVERED,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_location_update_rejects_non_finite_coordinates_and_accuracy(self):
        endpoint = f"/api/shipping/shipments/{self.shipment.pk}/update-location/"
        invalid_payloads = (
            {"latitude": "nan", "longitude": "32.5825"},
            {"latitude": "0.3476", "longitude": "inf"},
            {"latitude": "0.3476", "longitude": "32.5825", "accuracy": "nan"},
            {"latitude": "0.3476", "longitude": "32.5825", "accuracy": "inf"},
        )
        for payload in invalid_payloads:
            response = self.client.post(endpoint, payload, format="json")
            self.assertEqual(response.status_code, 400, (payload, response.data))
        from .models import ShipmentLocation
        self.assertEqual(ShipmentLocation.objects.filter(shipment=self.shipment).count(), 0)
        self.shipment.refresh_from_db()
        self.assertIsNone(self.shipment.current_latitude)
        self.assertIsNone(self.shipment.current_longitude)

    def test_location_update_rejects_control_characters_and_oversized_text(self):
        endpoint = f"/api/shipping/shipments/{self.shipment.pk}/update-location/"
        base = {"latitude": "0.3476", "longitude": "32.5825"}
        invalid_payloads = (
            {**base, "address": "Gate\x00 address"},
            {**base, "status_note": "x" * 256},
            {**base, "address": "x" * 501},
        )
        for payload in invalid_payloads:
            response = self.client.post(endpoint, payload, format="json")
            self.assertEqual(response.status_code, 400, (payload, response.data))
        from .models import ShipmentLocation
        self.assertEqual(ShipmentLocation.objects.filter(shipment=self.shipment).count(), 0)

    def test_cancelled_order_cannot_enter_fulfilment(self):
        from orders.models import Order
        from .models import Shipment

        self.order.status = Order.Status.CANCELLED
        self.order.save(update_fields=["status", "updated_at"])
        response = self.transition(Shipment.Status.PROCESSING)
        self.assertEqual(response.status_code, 409)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_unpaid_online_order_cannot_enter_fulfilment(self):
        from .models import Shipment

        self.order.payment_method = "mtn_momo"
        self.order.save(update_fields=["payment_method", "updated_at"])
        response = self.transition(Shipment.Status.PROCESSING)
        self.assertEqual(response.status_code, 409)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)


class SellerItemFulfilmentSecurityTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile
        from .models import SellerItemFulfilment, SellerItemFulfilmentEvent, Shipment

        User = get_user_model()
        self.seller_user = User.objects.create_user(
            username="item-seller-one", email="item-seller-one@example.test", password="test-password-123"
        )
        self.other_user = User.objects.create_user(
            username="item-seller-two", email="item-seller-two@example.test", password="test-password-123"
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user, store_name="Item Seller One", store_slug="item-seller-one",
            status=SellerProfile.Status.VERIFIED,
        )
        self.other_seller = SellerProfile.objects.create(
            user=self.other_user, store_name="Item Seller Two", store_slug="item-seller-two",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Seller Fulfilment Goods", slug="seller-fulfilment-goods")
        self.product = Product.objects.create(
            name="Seller-owned item", slug="seller-owned-item", category=category,
            seller=self.seller, sku="SELLER-FULFIL-001", price="120.00", currency="UGX",
            stock_quantity=5, status=Product.Status.ACTIVE,
        )
        self.other_product = Product.objects.create(
            name="Other seller item", slug="other-seller-item", category=category,
            seller=self.other_seller, sku="SELLER-FULFIL-002", price="90.00", currency="UGX",
            stock_quantity=5, status=Product.Status.ACTIVE,
        )
        self.buyer = User.objects.create_user(
            username="item-fulfilment-buyer", email="item-fulfilment-buyer@example.test"
        )
        self.order = Order.objects.create(
            user=self.buyer, status=Order.Status.PENDING, payment_method="cash_on_delivery",
            currency="UGX", shipping_address="DO NOT EXPOSE - private customer address",
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            seller_name=self.seller.store_name, unit_price="120.00", quantity=2,
        )
        self.other_item = OrderItem.objects.create(
            order=self.order, product=self.other_product, product_name=self.other_product.name,
            seller_name=self.other_seller.store_name, unit_price="90.00", quantity=1,
        )
        self.fulfilment = SellerItemFulfilment.objects.create(order_item=self.item, seller=self.seller)
        self.other_fulfilment = SellerItemFulfilment.objects.create(order_item=self.other_item, seller=self.other_seller)
        self.shipment = Shipment.objects.create(order=self.order)
        SellerItemFulfilmentEvent.objects.create(
            fulfilment=self.fulfilment, previous_status="", new_status="pending", actor=self.seller_user,
            note="Created for seller preparation.",
        )
        self.client.force_authenticate(self.seller_user)

    def test_seller_queue_contains_only_own_items_and_no_customer_private_data(self):
        response = self.client.get("/api/shipping/seller-fulfilments/")
        self.assertEqual(response.status_code, 200)
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.fulfilment.pk)
        self.assertNotIn("shipping_address", str(results))
        self.assertNotIn("DO NOT EXPOSE", str(results))
        self.assertNotIn("customer", results[0])

    def test_inactive_seller_cannot_list_or_transition_fulfilment(self):
        self.seller_user.is_active = False
        self.seller_user.save(update_fields=["is_active"])
        listing = self.client.get("/api/shipping/seller-fulfilments/")
        self.assertEqual(listing.status_code, 200)
        results = listing.data["results"] if isinstance(listing.data, dict) else listing.data
        self.assertEqual(results, [])
        transition = self.client.post(
            f"/api/shipping/seller-fulfilments/{self.fulfilment.pk}/transition/",
            {"status": "accepted", "note": "Attempt by inactive account."},
            format="json",
        )
        self.assertEqual(transition.status_code, 403)
        self.fulfilment.refresh_from_db()
        self.assertEqual(self.fulfilment.status, "pending")
        self.assertEqual(self.fulfilment.events.count(), 1)

    def test_seller_can_progress_own_item_to_handover_without_delivering_order(self):
        from .models import SellerItemFulfilment, Shipment
        for new_status in ["accepted", "preparing", "ready", "handed_over"]:
            response = self.client.post(
                f"/api/shipping/seller-fulfilments/{self.fulfilment.pk}/transition/",
                {"status": new_status, "note": "Packed safely"}, format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
        self.fulfilment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.fulfilment.status, SellerItemFulfilment.Status.HANDED_OVER)
        self.assertEqual(self.order.status, "pending")
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)
        self.assertEqual(self.fulfilment.events.count(), 5)
        from notifications.models import Notification
        buyer_updates = Notification.objects.filter(
            user=self.buyer, notification_type="order",
            related_type="order", related_id=self.order.pk,
        )
        self.assertEqual(buyer_updates.count(), 4)

    def test_seller_cannot_access_another_sellers_item(self):
        response = self.client.get(f"/api/shipping/seller-fulfilments/{self.other_fulfilment.pk}/")
        self.assertEqual(response.status_code, 404)
        response = self.client.post(
            f"/api/shipping/seller-fulfilments/{self.other_fulfilment.pk}/transition/",
            {"status": "accepted"}, format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_unverified_seller_cannot_advance_item(self):
        from sellers.models import SellerProfile
        self.seller.status = SellerProfile.Status.PENDING
        self.seller.save(update_fields=["status", "updated_at"])
        response = self.client.post(
            f"/api/shipping/seller-fulfilments/{self.fulfilment.pk}/transition/",
            {"status": "accepted"}, format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.fulfilment.refresh_from_db()
        self.assertEqual(self.fulfilment.status, "pending")

    def test_online_order_requires_verified_matching_payment_even_if_order_says_paid(self):
        from payments.models import Payment
        self.order.payment_method = "mtn_momo"
        self.order.status = "paid"
        self.order.total = "330.00"
        self.order.save(update_fields=["payment_method", "status", "total", "updated_at"])
        endpoint = f"/api/shipping/seller-fulfilments/{self.fulfilment.pk}/transition/"
        response = self.client.post(endpoint, {"status": "accepted"}, format="json")
        self.assertEqual(response.status_code, 409)
        self.fulfilment.refresh_from_db()
        self.assertEqual(self.fulfilment.status, "pending")

        Payment.objects.create(
            order=self.order, user=self.buyer, provider="mtn_momo",
            amount="329.00", currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        mismatch = self.client.post(endpoint, {"status": "accepted"}, format="json")
        self.assertEqual(mismatch.status_code, 409)
        Payment.objects.filter(order=self.order).update(amount="330.00")
        verified = self.client.post(endpoint, {"status": "accepted"}, format="json")
        self.assertEqual(verified.status_code, 200, verified.data)
        self.fulfilment.refresh_from_db()
        self.assertEqual(self.fulfilment.status, "accepted")

    def test_seller_cannot_skip_item_states_or_modify_shipment(self):
        response = self.client.post(
            f"/api/shipping/seller-fulfilments/{self.fulfilment.pk}/transition/",
            {"status": "handed_over"}, format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_fulfilment_event_records_are_immutable(self):
        from .models import SellerItemFulfilmentEvent
        event = self.fulfilment.events.first()
        event.note = "Changed audit history"
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()
        self.assertEqual(SellerItemFulfilmentEvent.objects.get(pk=event.pk).note, "Created for seller preparation.")


class SellerHandoverShipmentGateTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile
        from catalog.models import Category, Product
        from .models import SellerItemFulfilment, Shipment
        from .services import transition_shipment

        User = get_user_model()
        self.staff = User.objects.create_user(
            username="handover-gate-staff", email="handover-gate-staff@example.test", is_staff=True
        )
        seller_user = User.objects.create_user(
            username="handover-gate-seller", email="handover-gate-seller@example.test"
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Handover Gate Store", store_slug="handover-gate-store",
            status=SellerProfile.Status.VERIFIED,
        )
        buyer = User.objects.create_user(
            username="handover-gate-buyer", email="handover-gate-buyer@example.test"
        )
        category = Category.objects.create(name="Handover Gate Category", slug="handover-gate-category")
        product = Product.objects.create(
            name="Handover Gate Product", slug="handover-gate-product", category=category,
            seller=seller, sku="HANDOVER-GATE-001", price="10.00", currency="UGX",
            stock_quantity=2, status=Product.Status.ACTIVE,
        )
        self.order = Order.objects.create(
            user=buyer, status=Order.Status.PENDING, payment_method="cash_on_delivery"
        )
        item = OrderItem.objects.create(
            order=self.order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price="10.00", quantity=1,
        )
        self.item_fulfilment = SellerItemFulfilment.objects.create(order_item=item, seller=seller)
        self.shipment = Shipment.objects.create(order=self.order)
        self.transition_shipment = transition_shipment

    def test_staff_cannot_pick_up_before_all_seller_items_are_handed_over(self):
        self.transition_shipment(self.shipment.pk, "processing", self.staff)
        with self.assertRaisesMessage(ValueError, "Every seller-owned order item"):
            self.transition_shipment(self.shipment.pk, "picked_up", self.staff)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, "processing")


class DeliveryProofWorkflowTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from shipping.models import Shipment
        User = get_user_model()
        self.customer = User.objects.create_user(username="pod-customer", email="pod-customer@example.test")
        self.staff = User.objects.create_user(username="pod-staff", email="pod-staff@example.test", is_staff=True)
        grant_division_access(self.staff, "logistics", "supervisor")
        self.order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.PENDING, shipping_address="Private delivery address",
        )
        self.shipment = Shipment.objects.create(order=self.order)
        self.client.force_authenticate(self.staff)

    def advance_to_out_for_delivery(self):
        from shipping.models import Shipment
        from shipping.services import transition_shipment
        for state in [
            Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP,
            Shipment.Status.IN_TRANSIT, Shipment.Status.OUT_FOR_DELIVERY,
        ]:
            transition_shipment(self.shipment.pk, state, self.staff)

    def test_delivery_requires_recipient_and_method_before_state_changes(self):
        from shipping.models import Shipment, DeliveryProof
        from shipping.services import transition_shipment
        self.advance_to_out_for_delivery()
        with self.assertRaisesMessage(ValueError, "Delivery confirmation requires"):
            transition_shipment(self.shipment.pk, Shipment.Status.DELIVERED, self.staff)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.OUT_FOR_DELIVERY)
        self.assertFalse(DeliveryProof.objects.filter(shipment=self.shipment).exists())

    def record_verified_delivery_checkpoint(self):
        from django.utils import timezone
        from shipping.models import ShipmentVerificationChallenge, ShipmentVerificationEvent
        now = timezone.now()
        challenge = ShipmentVerificationChallenge.objects.create(
            shipment=self.shipment,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            code_hash="a" * 64,
            issued_by=self.staff,
            expires_at=now,
            consumed_at=now,
        )
        ShipmentVerificationEvent.objects.create(
            challenge=challenge, actor=self.staff,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            result="verified", detail="Customer QR and shipment OTP both verified.",
        )

    def test_staff_delivery_records_immutable_proof_and_notifies_customer(self):
        from shipping.models import Shipment, DeliveryProof
        from notifications.models import Notification
        from shipping.models import DeliveryPartner, FleetDriver, FleetVehicle, ShipmentAssignment, ShipmentAssignmentEvent
        self.advance_to_out_for_delivery()
        self.record_verified_delivery_checkpoint()
        partner = DeliveryPartner.objects.create(name="Delivery release partner", code="release-partner")
        driver = FleetDriver.objects.create(
            partner=partner, full_name="Release Driver", phone="+256700000041",
            licence_number="RELEASE-041",
        )
        vehicle = FleetVehicle.objects.create(
            partner=partner, registration_number="UAX 041A", vehicle_type="Van",
        )
        assignment = ShipmentAssignment.objects.create(
            shipment=self.shipment, partner=partner, driver=driver,
            vehicle=vehicle, assigned_by=self.staff,
        )
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/transition/",
            {
                "status": Shipment.Status.DELIVERED,
                "delivery_proof": {
                    "recipient_name": "Customer at address",
                    "method": "recipient",
                    "delivery_note": "Package handed to recipient.",
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.shipment.refresh_from_db()
        proof = DeliveryProof.objects.get(shipment=self.shipment)
        self.assertEqual(proof.recorded_by, self.staff)
        self.assertEqual(proof.recipient_name, "Customer at address")
        self.assertEqual(response.data["delivery_proof"]["method"], "recipient")
        assignment.refresh_from_db()
        self.assertFalse(assignment.active)
        self.assertIsNotNone(assignment.released_at)
        release_event = ShipmentAssignmentEvent.objects.get(assignment=assignment, action="released")
        self.assertEqual(release_event.actor, self.staff)
        self.assertIn("verified delivery", release_event.detail)
        self.assertEqual(
            Notification.objects.filter(user=self.customer, related_type="order", related_id=self.order.pk).count(),
            1,
        )
        with self.assertRaisesMessage(ValueError, "cannot be deleted"):
            proof.delete()

    def test_invalid_delivery_method_is_rejected(self):
        from shipping.models import Shipment
        from shipping.services import transition_shipment
        self.advance_to_out_for_delivery()
        self.record_verified_delivery_checkpoint()
        with self.assertRaisesMessage(ValueError, "valid delivery method"):
            transition_shipment(
                self.shipment.pk, Shipment.Status.DELIVERED, self.staff,
                delivery_proof={"recipient_name": "Someone", "method": "unknown"},
            )

    def test_delivery_proof_rejects_non_text_and_control_characters(self):
        from shipping.models import Shipment
        from shipping.services import transition_shipment
        self.advance_to_out_for_delivery()
        self.record_verified_delivery_checkpoint()
        invalid_proofs = [
            {"recipient_name": {"name": "Someone"}, "method": "recipient"},
            {"recipient_name": "Someone", "method": "recipient", "delivery_note": ["not", "text"]},
            {"recipient_name": "Someone\x00Else", "method": "recipient"},
            {"recipient_name": "Someone", "method": "recipient", "delivery_note": "bad\x00note"},
        ]
        for proof in invalid_proofs:
            with self.subTest(proof=proof):
                with self.assertRaises(ValueError):
                    transition_shipment(
                        self.shipment.pk, Shipment.Status.DELIVERED, self.staff,
                        delivery_proof=proof,
                    )
                self.shipment.refresh_from_db()
                self.assertEqual(self.shipment.status, Shipment.Status.OUT_FOR_DELIVERY)

    def test_shipment_transition_events_are_append_only(self):
        from shipping.models import ShipmentEvent
        self.advance_to_out_for_delivery()
        event = ShipmentEvent.objects.filter(shipment=self.shipment).first()
        self.assertIsNotNone(event)
        with self.assertRaisesMessage(ValueError, "immutable"):
            event.save()
        with self.assertRaisesMessage(ValueError, "cannot be deleted"):
            event.delete()


class ReturnCollectionInspectionWorkflowTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from shipping.models import ReturnRequest
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="return-customer", email="return-customer@example.test"
        )
        self.other_customer = User.objects.create_user(
            username="return-other", email="return-other@example.test"
        )
        self.staff = User.objects.create_user(
            username="return-staff", email="return-staff@example.test", is_staff=True
        )
        from django.contrib.auth.models import Group
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:shopping:supervisor"))
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery", shipping_address="Private address",
        )
        self.other_order = Order.objects.create(
            user=self.other_customer, status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery",
        )
        self.client.force_authenticate(self.customer)
        self.ReturnRequest = ReturnRequest

    def submit(self, order_id=None):
        return self.client.post(
            "/api/shipping/returns/",
            {"order": order_id or self.order.pk, "reason": "The item arrived damaged and cannot be used."},
            format="json",
        )

    def test_customer_can_request_return_only_for_own_delivered_order(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], self.ReturnRequest.Status.REQUESTED)
        self.assertEqual(response.data["user"], self.customer.pk)
        self.assertEqual(self.submit(self.other_order.pk).status_code, 403)

    def test_return_reason_rejects_control_characters_without_creating_request(self):
        for reason in ("The item arrived damaged" + chr(0) + " and cannot be used.", "The item arrived damaged" + chr(127) + " and cannot be used."):
            with self.subTest(reason=repr(reason)):
                response = self.client.post(
                    "/api/shipping/returns/",
                    {"order": self.order.pk, "reason": reason},
                    format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.ReturnRequest.objects.count(), 0)

    def test_return_request_requires_delivered_order_and_prevents_duplicate_active_request(self):
        from orders.models import Order
        not_delivered = Order.objects.create(
            user=self.customer, status=Order.Status.SHIPPED, payment_method="cash_on_delivery"
        )
        self.assertEqual(self.submit(not_delivered.pk).status_code, 400)
        self.assertEqual(self.submit().status_code, 201)
        duplicate = self.submit()
        self.assertEqual(duplicate.status_code, 400)

    def test_customer_cannot_edit_or_delete_return_request(self):
        self.assertEqual(self.submit().status_code, 201)
        request_id = self.ReturnRequest.objects.get(order=self.order).pk
        self.assertEqual(self.client.patch(
            f"/api/shipping/returns/{request_id}/", {"status": "refunded"}, format="json"
        ).status_code, 405)
        self.assertEqual(self.client.delete(f"/api/shipping/returns/{request_id}/").status_code, 405)

    def test_unrelated_customer_cannot_list_retrieve_or_filter_another_customers_return(self):
        created = self.submit()
        self.assertEqual(created.status_code, 201, created.data)
        return_id = created.data["id"]

        self.client.force_authenticate(self.other_customer)
        listing = self.client.get("/api/shipping/returns/")
        filtered = self.client.get(
            "/api/shipping/returns/", {"order_id": self.order.pk}
        )
        detail = self.client.get(f"/api/shipping/returns/{return_id}/")

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data["results"]), 0)
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(len(filtered.data["results"]), 0)
        self.assertEqual(detail.status_code, 404)

    def test_invalid_return_order_filter_returns_no_records(self):
        created = self.submit()
        self.assertEqual(created.status_code, 201, created.data)
        self.client.force_authenticate(self.other_customer)
        for value in ("invalid", "0", "-5"):
            with self.subTest(order_id=value):
                response = self.client.get(
                    "/api/shipping/returns/", {"order_id": value}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data["results"]), 0)

    def test_collection_and_inspection_reject_non_text_and_control_characters(self):
        from shipping.models import ReturnRequest, ReturnRequestEvent
        self.assertEqual(self.submit().status_code, 201)
        return_request = ReturnRequest.objects.get(order=self.order)
        self.client.force_authenticate(self.staff)
        self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "approve", "staff_note": "Approved for collection."},
            format="json",
        )
        for note in (["forged"], "Contains" + chr(0) + "control", "Contains" + chr(127) + "control"):
            with self.subTest(stage="collection", note=repr(note)):
                response = self.client.post(
                    f"/api/shipping/returns/{return_request.pk}/mark-collected/",
                    {"staff_note": note}, format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, ReturnRequest.Status.APPROVED)
        self.assertFalse(ReturnRequestEvent.objects.filter(return_request=return_request, action="collection_recorded").exists())
        self.client.post(
            f"/api/shipping/returns/{return_request.pk}/mark-collected/",
            {"staff_note": "Collected from customer."}, format="json",
        )
        for note in ({"unexpected": "object"}, "Contains" + chr(0) + "control", "Contains" + chr(127) + "control"):
            with self.subTest(stage="inspection", note=repr(note)):
                response = self.client.post(
                    f"/api/shipping/returns/{return_request.pk}/mark-received/",
                    {"inspection_note": note}, format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, ReturnRequest.Status.COLLECTED)
        self.assertFalse(ReturnRequestEvent.objects.filter(return_request=return_request, action="inspection_recorded").exists())

    def test_staff_review_collection_and_inspection_are_separate_steps(self):
        from notifications.models import Notification
        self.assertEqual(self.submit().status_code, 201)
        return_request = self.ReturnRequest.objects.get(order=self.order)
        self.client.force_authenticate(self.staff)

        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "approve", "staff_note": "Return approved for collection."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, self.ReturnRequest.Status.APPROVED)
        self.assertEqual(return_request.reviewed_by, self.staff)
        self.assertIsNotNone(return_request.reviewed_at)

        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/mark-collected/",
            {"staff_note": "Collected from customer at agreed location."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, self.ReturnRequest.Status.COLLECTED)
        self.assertEqual(return_request.collected_by, self.staff)
        self.assertIsNotNone(return_request.collected_at)

        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/mark-received/",
            {"inspection_note": "Package inspected; damage recorded."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, self.ReturnRequest.Status.RECEIVED)
        self.assertEqual(return_request.received_by, self.staff)
        self.assertIsNotNone(return_request.received_at)
        from shipping.models import ReturnRequestEvent
        events = list(return_request.events.order_by("created_at", "pk"))
        self.assertEqual([event.to_status for event in events], [
            self.ReturnRequest.Status.REQUESTED,
            self.ReturnRequest.Status.APPROVED,
            self.ReturnRequest.Status.COLLECTED,
            self.ReturnRequest.Status.RECEIVED,
        ])
        self.assertEqual(events[0].actor, self.customer)
        self.assertEqual(events[-1].actor, self.staff)
        self.assertEqual(response.data["events"][-1]["action"], "inspection_recorded")
        with self.assertRaisesMessage(ValueError, "immutable"):
            events[-1].save()
        with self.assertRaisesMessage(ValueError, "cannot be deleted"):
            events[-1].delete()
        self.assertNotEqual(return_request.status, self.ReturnRequest.Status.REFUNDED)
        self.assertGreaterEqual(
            Notification.objects.filter(user=self.customer, related_type="return_request").count(), 4
        )
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.submit().status_code, 400)

    def test_unscoped_admin_cannot_collect_or_receive_returns(self):
        from django.contrib.auth import get_user_model
        self.assertEqual(self.submit().status_code, 201)
        return_request = self.ReturnRequest.objects.get(order=self.order)
        unscoped = get_user_model().objects.create_user(
            username="return-unscoped-admin",
            email="return-unscoped-admin@example.test",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_authenticate(unscoped)
        collected = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/mark-collected/",
            {"staff_note": "Collected from customer at agreed location."},
            format="json",
        )
        self.assertEqual(collected.status_code, 403)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, self.ReturnRequest.Status.REQUESTED)
        self.client.force_authenticate(self.staff)
        approved = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "approve", "staff_note": "Approved for collection."},
            format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.client.force_authenticate(unscoped)
        received = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/mark-received/",
            {"inspection_note": "Package inspected and condition recorded."},
            format="json",
        )
        self.assertEqual(received.status_code, 403)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, self.ReturnRequest.Status.APPROVED)

    def test_unscoped_staff_cannot_make_return_decisions(self):
        from django.contrib.auth import get_user_model
        self.assertEqual(self.submit().status_code, 201)
        return_request = self.ReturnRequest.objects.get(order=self.order)
        unscoped = get_user_model().objects.create_user(
            username="return-unscoped-staff",
            email="return-unscoped-staff@example.test",
            is_staff=True,
        )
        self.client.force_authenticate(unscoped)
        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "approve", "staff_note": "Approved for return collection."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_return_review_rejects_non_text_decision_or_note_without_state_change(self):
        self.assertEqual(self.submit().status_code, 201)
        return_request = self.ReturnRequest.objects.get(order=self.order)
        self.client.force_authenticate(self.staff)
        invalid_payloads = [
            {"decision": ["approve"], "staff_note": "Valid note."},
            {"decision": "approve", "staff_note": ["not", "text"]},
            {"decision": None, "staff_note": "Valid note."},
            {"decision": "approve", "staff_note": None},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post(
                    f"/api/shipping/returns/{return_request.pk}/review/",
                    payload, format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
                return_request.refresh_from_db()
                self.assertEqual(return_request.status, self.ReturnRequest.Status.REQUESTED)
                self.assertIsNone(return_request.reviewed_by_id)
        self.assertEqual(return_request.events.count(), 1)

    def test_return_review_rejects_control_characters_without_state_change(self):
        self.assertEqual(self.submit().status_code, 201)
        return_request = self.ReturnRequest.objects.get(order=self.order)
        self.client.force_authenticate(self.staff)
        for note in ("Approved" + chr(10) + "without a clean line.", "Approved" + chr(127) + " note."):
            with self.subTest(note=repr(note)):
                response = self.client.post(
                    f"/api/shipping/returns/{return_request.pk}/review/",
                    {"decision": "approve", "staff_note": note},
                    format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
                return_request.refresh_from_db()
                self.assertEqual(return_request.status, self.ReturnRequest.Status.REQUESTED)
        self.assertEqual(return_request.events.count(), 1)

    def test_customer_cannot_review_return_and_rejection_requires_explanation(self):
        self.assertEqual(self.submit().status_code, 201)
        return_request = self.ReturnRequest.objects.get(order=self.order)
        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "approve"}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "reject", "staff_note": "No."}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            f"/api/shipping/returns/{return_request.pk}/review/",
            {"decision": "reject", "staff_note": "This item is outside the return policy."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return_request.refresh_from_db()
        self.assertEqual(return_request.status, self.ReturnRequest.Status.REJECTED)


class ReturnStockDispositionTests(APITestCase):
    def setUp(self):
        import uuid
        from decimal import Decimal
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from shipping.models import ReturnRequest

        User = get_user_model()
        self.customer = User.objects.create_user(
            username="disposition-customer", email="disposition-customer@example.test"
        )
        self.original_reviewer = User.objects.create_user(
            username="disposition-original-reviewer",
            email="disposition-original-reviewer@example.test", is_staff=True,
        )
        self.inspector = User.objects.create_user(
            username="disposition-inspector",
            email="disposition-inspector@example.test", is_staff=True,
        )
        self.supervisor = User.objects.create_user(
            username="disposition-supervisor",
            email="disposition-supervisor@example.test", is_staff=True,
        )
        supervisor_group = Group.objects.create(name="ETG:DIVISION:shopping:supervisor")
        self.original_reviewer.groups.add(supervisor_group)
        self.inspector.groups.add(supervisor_group)
        self.supervisor.groups.add(supervisor_group)

        category = Category.objects.create(name="Disposition test", slug="disposition-test")
        self.product = Product.objects.create(
            name="Return test item", slug="return-test-item", category=category,
            sku="RETURN-TEST-001", price=Decimal("10000.00"), stock_quantity=4,
            status=Product.Status.ACTIVE,
        )
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery",
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            unit_price=Decimal("10000.00"), quantity=3,
        )
        self.return_request = ReturnRequest.objects.create(
            order=self.order, order_item=self.item, user=self.customer,
            reason="Item returned for inspection.",
            status=ReturnRequest.Status.RECEIVED,
            reviewed_by=self.original_reviewer,
            received_by=self.inspector,
        )
        self.url = f"/api/shipping/returns/{self.return_request.pk}/stock-disposition/"
        self.payload = {
            "decision": "resalable",
            "quantity": 2,
            "condition_notes": "Both units are sealed and pass inspection.",
            "review_note": "Approved for resale after inspection.",
        }

    def submit_disposition(self, key=None, payload=None, user=None):
        import uuid
        self.client.force_authenticate(user or self.supervisor)
        return self.client.post(
            self.url, payload or self.payload, format="json",
            HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()),
        )

    def test_disposition_rejects_malformed_evidence_without_changing_stock(self):
        from shipping.models import ReturnStockDisposition
        from catalog.models import StockMovement
        cases = [
            {"decision": ["resalable"]},
            {"condition_notes": "Damaged" + chr(0) + " item condition."},
            {"review_note": "Approved" + chr(127) + " for resale."},
            {"condition_notes": ["sealed and inspected"]},
            {"review_note": None},
        ]
        for change in cases:
            with self.subTest(change=change):
                payload = dict(self.payload)
                payload.update(change)
                response = self.submit_disposition(payload=payload)
                self.assertEqual(response.status_code, 400, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)
        self.assertEqual(ReturnStockDisposition.objects.count(), 0)
        self.assertFalse(StockMovement.objects.filter(movement_type=StockMovement.MovementType.RETURN_RESTOCK).exists())

    def test_resalable_disposition_restock_is_atomic_and_idempotent(self):
        from catalog.models import StockMovement
        from shipping.models import ReturnStockDisposition
        import uuid
        key = uuid.uuid4()
        response = self.submit_disposition(key=key)
        self.assertEqual(response.status_code, 201, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 6)
        movement = StockMovement.objects.get(source_reference__startswith="return_disposition:")
        self.assertEqual(movement.quantity_delta, 2)
        self.assertEqual(movement.quantity_before, 4)
        self.assertEqual(movement.quantity_after, 6)
        self.assertEqual(movement.movement_type, StockMovement.MovementType.RETURN_RESTOCK)
        retry = self.submit_disposition(key=key)
        self.assertEqual(retry.status_code, 200, retry.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 6)
        self.assertEqual(ReturnStockDisposition.objects.filter(return_request=self.return_request).count(), 1)

    def test_damaged_and_not_restockable_dispositions_never_increase_stock(self):
        from shipping.models import ReturnStockDisposition
        for decision in ["damaged", "not_restockable"]:
            with self.subTest(decision=decision):
                return_request = ReturnStockDispositionTests._new_return(
                    self, suffix=decision
                )
                self.url = f"/api/shipping/returns/{return_request.pk}/stock-disposition/"
                payload = dict(self.payload, decision=decision, quantity=1)
                response = self.submit_disposition(payload=payload)
                self.assertEqual(response.status_code, 201, response.data)
                self.product.refresh_from_db()
                self.assertEqual(self.product.stock_quantity, 4)
                self.assertEqual(response.data["stock_changed"], False)

    def test_inspector_and_original_reviewer_cannot_approve_disposition(self):
        response = self.submit_disposition(user=self.inspector)
        self.assertEqual(response.status_code, 403)
        response = self.submit_disposition(user=self.original_reviewer)
        self.assertEqual(response.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_itemless_return_and_over_quantity_are_rejected(self):
        from shipping.models import ReturnRequest
        itemless = ReturnRequest.objects.create(
            order=self.order, user=self.customer, reason="Itemless return.",
            status=ReturnRequest.Status.RECEIVED,
            reviewed_by=self.original_reviewer, received_by=self.inspector,
        )
        self.url = f"/api/shipping/returns/{itemless.pk}/stock-disposition/"
        response = self.submit_disposition()
        self.assertEqual(response.status_code, 409)
        self.url = f"/api/shipping/returns/{self.return_request.pk}/stock-disposition/"
        response = self.submit_disposition(payload=dict(self.payload, quantity=4))
        self.assertEqual(response.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_cumulative_dispositions_cannot_exceed_ordered_quantity(self):
        import uuid
        from shipping.models import ReturnRequest, ReturnStockDisposition
        prior = ReturnRequest.objects.create(
            order=self.order, order_item=self.item, user=self.customer,
            reason="Earlier partial return.",
            status=ReturnRequest.Status.RECEIVED,
            reviewed_by=self.original_reviewer,
            received_by=self.inspector,
        )
        ReturnStockDisposition.objects.create(
            return_request=prior,
            decision=ReturnStockDisposition.Decision.DAMAGED,
            quantity=2,
            condition_notes="Two units were damaged on inspection.",
            inspected_by=self.inspector,
            reviewed_by=self.supervisor,
            review_note="Damage confirmed; do not restock.",
            idempotency_key=uuid.uuid4(),
        )
        response = self.submit_disposition(payload=dict(self.payload, quantity=2))
        self.assertEqual(response.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_idempotency_key_reuse_with_changed_evidence_conflicts(self):
        import uuid
        key = uuid.uuid4()
        response = self.submit_disposition(key=key)
        self.assertEqual(response.status_code, 201, response.data)
        retry = self.submit_disposition(
            key=key, payload=dict(self.payload, quantity=1)
        )
        self.assertEqual(retry.status_code, 409)

    def test_customer_return_api_exposes_safe_disposition_without_internal_notes(self):
        import uuid
        from shipping.models import ReturnRequest, ReturnStockDisposition

        ReturnStockDisposition.objects.create(
            return_request=self.return_request,
            decision=ReturnStockDisposition.Decision.DAMAGED,
            quantity=1,
            condition_notes="Packaging was torn and the unit is visibly damaged.",
            inspected_by=self.inspector,
            reviewed_by=self.supervisor,
            review_note="Confirmed damage; excluded from available stock.",
            idempotency_key=uuid.uuid4(),
        )
        from shipping.models import ReturnRequestEvent
        ReturnRequestEvent.objects.create(
            return_request=self.return_request,
            from_status=ReturnRequest.Status.RECEIVED,
            to_status=ReturnRequest.Status.RECEIVED,
            actor=self.supervisor,
            action="stock_disposition",
            note="Internal supervisor note: confirmed damage; excluded from stock.",
        )
        self.client.force_authenticate(self.customer)
        response = self.client.get("/api/shipping/returns/")
        self.assertEqual(response.status_code, 200, response.data)
        rows = response.data.get("results", response.data)
        row = next(item for item in rows if item["id"] == self.return_request.pk)
        self.assertEqual(row["stock_disposition"]["decision"], "damaged")
        self.assertEqual(row["stock_disposition"]["quantity"], 1)
        self.assertIn("decision_display", row["stock_disposition"])
        self.assertNotIn("condition_notes", row["stock_disposition"])
        self.assertNotIn("review_note", row["stock_disposition"])
        self.assertNotIn("inspected_by", row["stock_disposition"])
        self.assertNotIn("reviewed_by", row["stock_disposition"])
        self.assertNotIn("staff_note", row)
        self.assertNotIn("reviewed_by", row)
        self.assertNotIn("collected_by", row)
        self.assertNotIn("received_by", row)
        self.assertTrue(row["events"])
        self.assertNotIn("note", row["events"][0])
        self.assertNotIn("actor_username", row["events"][0])

    def test_other_customer_cannot_read_return_or_disposition(self):
        from django.contrib.auth import get_user_model
        other = get_user_model().objects.create_user(
            username="disposition-other-customer",
            email="disposition-other@example.test",
        )
        self.client.force_authenticate(other)
        response = self.client.get("/api/shipping/returns/")
        self.assertEqual(response.status_code, 200, response.data)
        rows = response.data.get("results", response.data)
        self.assertFalse(any(item["id"] == self.return_request.pk for item in rows))

    def test_customer_can_filter_return_history_to_one_order(self):
        from decimal import Decimal
        from orders.models import Order, OrderItem
        from shipping.models import ReturnRequest

        other_order = Order.objects.create(
            user=self.customer,
            status=Order.Status.DELIVERED,
            payment_method="cash_on_delivery",
        )
        other_item = OrderItem.objects.create(
            order=other_order,
            product=self.product,
            product_name=self.product.name,
            unit_price=Decimal("10000.00"),
            quantity=1,
        )
        other_return = ReturnRequest.objects.create(
            order=other_order,
            order_item=other_item,
            user=self.customer,
            reason="A separate order item needs inspection.",
            status=ReturnRequest.Status.RECEIVED,
            reviewed_by=self.original_reviewer,
            received_by=self.inspector,
        )

        self.client.force_authenticate(self.customer)
        response = self.client.get(
            f"/api/shipping/returns/?order_id={self.order.pk}"
        )
        self.assertEqual(response.status_code, 200, response.data)
        rows = response.data.get("results", response.data)
        self.assertEqual([row["id"] for row in rows], [self.return_request.pk])
        self.assertNotIn(other_return.pk, [row["id"] for row in rows])

    def _new_return(self, suffix):
        from shipping.models import ReturnRequest
        return ReturnRequest.objects.create(
            order=self.order, order_item=self.item, user=self.customer,
            reason=f"Additional {suffix} return.",
            status=ReturnRequest.Status.RECEIVED,
            reviewed_by=self.original_reviewer,
            received_by=self.inspector,
        )


class ShipmentLocationAuditActorTests(APITestCase):
    def test_location_updates_record_the_authenticated_staff_actor(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment, ShipmentEvent

        User = get_user_model()
        customer = User.objects.create_user(
            username="location-audit-customer", email="location-audit-customer@example.test"
        )
        staff = User.objects.create_user(
            username="location-audit-staff", email="location-audit-staff@example.test", is_staff=True
        )
        grant_division_access(staff, "logistics", "supervisor")
        order = Order.objects.create(
            user=customer, payment_method="cash_on_delivery",
            status=Order.Status.PENDING,
        )
        shipment = Shipment.objects.create(order=order)
        self.client.force_authenticate(staff)

        response = self.client.post(
            f"/api/shipping/shipments/{shipment.pk}/update-location/",
            {
                "latitude": 0.3476,
                "longitude": 32.5825,
                "status": Shipment.Status.PENDING,
                "status_note": "Arrived at dispatch hub.",
                "address": "Dispatch hub",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        event = ShipmentEvent.objects.get(shipment=shipment)
        self.assertEqual(event.actor, staff)
        self.assertEqual(event.location, "Dispatch hub")
        self.assertEqual(event.description, "Arrived at dispatch hub.")

class LogisticsOperationsSummaryTests(APITestCase):
    def setUp(self):
        from datetime import timedelta
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        from orders.models import Order
        from .models import Shipment, ShipmentEvent

        User = get_user_model()
        self.customer = User.objects.create_user(
            username="logistics-report-customer", email="logistics-report-customer@example.test"
        )
        self.staff = User.objects.create_user(
            username="logistics-report-staff", email="logistics-report-staff@example.test", is_staff=True
        )
        grant_division_access(self.staff, "logistics", "viewer")
        today = timezone.localdate()
        overdue_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.PENDING, shipping_address="Secret customer address",
        )
        self.overdue = Shipment.objects.create(
            order=overdue_order, estimated_delivery=today - timedelta(days=2),
            destination_address="Secret customer address",
        )
        delivered_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.DELIVERED,
        )
        self.delivered = Shipment.objects.create(
            order=delivered_order, status=Shipment.Status.DELIVERED,
            estimated_delivery=today, actual_delivery_date=today,
        )
        late_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.DELIVERED,
        )
        self.late_delivered = Shipment.objects.create(
            order=late_order, status=Shipment.Status.DELIVERED,
            estimated_delivery=today - timedelta(days=1), actual_delivery_date=today,
        )
        unscored_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.DELIVERED,
        )
        self.unscored_delivered = Shipment.objects.create(
            order=unscored_order, status=Shipment.Status.DELIVERED,
            actual_delivery_date=today,
        )
        ShipmentEvent.objects.create(
            shipment=self.overdue,
            event_type=ShipmentEvent.EventType.ATTEMPTED_DELIVERY,
            title="Delivery attempt recorded",
            description="Private courier note",
        )

    def test_operations_summary_is_staff_only_and_contains_aggregates_only(self):
        response = self.client.get("/api/shipping/shipments/operations-summary/")
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/shipping/shipments/operations-summary/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["shipments"]["total"], 4)
        self.assertEqual(response.data["shipments"]["by_status"]["pending"], 1)
        self.assertEqual(response.data["shipments"]["by_status"]["delivered"], 3)
        self.assertEqual(response.data["shipments"]["overdue_active"], 1)
        self.assertEqual(response.data["shipments"]["delivered_today"], 3)
        self.assertEqual(response.data["shipments"]["delivered_this_month"], 3)
        performance = response.data["delivery_performance"]
        self.assertEqual(performance["delivered_with_estimate"], 2)
        self.assertEqual(performance["on_time"], 1)
        self.assertEqual(performance["late"], 1)
        self.assertEqual(performance["without_estimate"], 1)
        self.assertEqual(performance["on_time_rate_percent"], 50.0)
        self.assertEqual(len(performance["trend_last_7_days"]), 7)
        self.assertEqual(performance["trend_last_7_days"][-1]["delivered"], 3)
        self.assertEqual(response.data["shipments"]["with_delivery_exceptions"], 1)
        self.assertEqual(response.data["seller_handover"]["total_items"], 0)
        self.assertEqual(response.data["shipments"]["awaiting_seller_handover"], 0)
        self.assertEqual(response.data["shipments"]["ready_for_carrier_pickup"], 0)
        self.assertEqual(response.data["shipments"]["awaiting_customer_verification"], 0)
        self.assertEqual(response.data["verification"]["rejected_today"], 0)
        self.assertEqual(response.data["exception_review"]["open_count"], 1)
        self.assertEqual(response.data["exception_review"]["escalated_count"], 0)
        self.assertEqual(response.data["exception_review"]["overdue_count"], 0)
        self.assertEqual(response.data["exception_review"]["resolved_today"], 0)
        self.assertEqual(response.data["exception_review"]["review_sla_hours"], 4)
        self.assertNotIn("destination_address", response.data)
        self.assertNotIn("customer", response.data)
        self.assertNotIn("Private courier note", str(response.data))
        self.assertNotIn("Secret customer address", str(response.data))

    def test_carrier_performance_groups_recorded_labels_and_excludes_private_data(self):
        from .models import ShipmentEvent

        self.delivered.carrier = "Kampala Express"
        self.delivered.save(update_fields=["carrier"])
        self.late_delivered.carrier = "Kampala Express"
        self.late_delivered.save(update_fields=["carrier"])
        self.overdue.carrier = "Lake Route"
        self.overdue.save(update_fields=["carrier"])
        self.unscored_delivered.carrier = ""
        self.unscored_delivered.save(update_fields=["carrier"])
        ShipmentEvent.objects.create(
            shipment=self.late_delivered,
            event_type=ShipmentEvent.EventType.EXCEPTION,
            title="Carrier exception",
            description="Private carrier note",
        )

        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/shipping/shipments/operations-summary/")
        self.assertEqual(response.status_code, 200, response.data)
        report = response.data["carrier_performance"]
        self.assertEqual(report["carrier_count"], 3)
        carriers = {row["carrier"]: row for row in report["carriers"]}
        self.assertEqual(carriers["Kampala Express"]["total"], 2)
        self.assertEqual(carriers["Kampala Express"]["delivered"], 2)
        self.assertEqual(carriers["Kampala Express"]["scored"], 2)
        self.assertEqual(carriers["Kampala Express"]["on_time"], 1)
        self.assertEqual(carriers["Kampala Express"]["late"], 1)
        self.assertEqual(carriers["Kampala Express"]["on_time_rate_percent"], 50.0)
        self.assertEqual(carriers["Kampala Express"]["exceptions"], 1)
        self.assertEqual(carriers["Lake Route"]["active"], 1)
        self.assertEqual(carriers["Unassigned"]["without_estimate"], 1)
        self.assertNotIn("Private carrier note", str(response.data))
        self.assertNotIn("Secret customer address", str(response.data))
        self.assertNotIn("destination_address", response.data)

    def test_seller_handover_performance_uses_immutable_event_timestamps(self):
        from datetime import timedelta
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile
        from .models import SellerItemFulfilment, SellerItemFulfilmentEvent

        User = get_user_model()
        seller_user = User.objects.create_user(
            username="handover-metric-seller", email="handover-metric-seller@example.test"
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Handover Metric Store",
            store_slug="handover-metric-store", status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Handover Metric Goods", slug="handover-metric-goods")
        product = Product.objects.create(
            name="Handover Metric Item", slug="handover-metric-item",
            category=category, seller=seller, sku="HANDOVER-METRIC-01",
            price="10.00", currency="UGX", stock_quantity=2, status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery", status=Order.Status.PENDING,
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price="10.00", quantity=1,
        )
        fulfilment = SellerItemFulfilment.objects.create(
            order_item=item, seller=seller, status=SellerItemFulfilment.Status.HANDED_OVER,
        )
        accepted = SellerItemFulfilmentEvent.objects.create(
            fulfilment=fulfilment, previous_status=SellerItemFulfilment.Status.PENDING,
            new_status=SellerItemFulfilment.Status.ACCEPTED, actor=seller_user,
        )
        handed = SellerItemFulfilmentEvent.objects.create(
            fulfilment=fulfilment, previous_status=SellerItemFulfilment.Status.READY,
            new_status=SellerItemFulfilment.Status.HANDED_OVER, actor=seller_user,
        )
        handed_at = timezone.now() - timedelta(hours=6)
        accepted_at = handed_at - timedelta(hours=24)
        SellerItemFulfilmentEvent.objects.filter(pk=accepted.pk).update(created_at=accepted_at)
        SellerItemFulfilmentEvent.objects.filter(pk=handed.pk).update(created_at=handed_at)

        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/shipping/shipments/operations-summary/")
        self.assertEqual(response.status_code, 200, response.data)
        performance = response.data["seller_handover_performance"]
        self.assertEqual(performance["completed_with_timing"], 1)
        self.assertEqual(performance["average_hours_to_handover"], 24.0)
        self.assertEqual(performance["median_hours_to_handover"], 24.0)
        self.assertEqual(performance["within_24_hours"], 1)
        self.assertEqual(performance["within_24_hours_rate_percent"], 100.0)
        self.assertEqual(performance["completed_without_acceptance_event"], 0)
        self.assertEqual(len(performance["trend_last_7_days"]), 7)
        self.assertNotIn("Handover Metric Store", str(response.data))
        self.assertNotIn("customer", response.data)

    def test_summary_distinguishes_handover_carrier_readiness_and_customer_checkpoint(self):
        from datetime import timedelta
        from django.utils import timezone
        from django.contrib.auth import get_user_model
        from catalog.models import Category, Product
        from orders.models import Order, OrderItem
        from sellers.models import SellerProfile
        from .models import (
            SellerItemFulfilment, Shipment, ShipmentVerificationChallenge,
            ShipmentVerificationEvent,
        )
        User = get_user_model()
        seller_user = User.objects.create_user(
            username="summary-seller", email="summary-seller@example.test"
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Summary Seller", store_slug="summary-seller",
            status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Summary Goods", slug="summary-goods")
        product = Product.objects.create(
            name="Summary Item", slug="summary-item", category=category, seller=seller,
            sku="SUMMARY-001", price="10.00", currency="UGX", stock_quantity=3,
            status=Product.Status.ACTIVE,
        )
        waiting_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery", status=Order.Status.PENDING,
        )
        item = OrderItem.objects.create(
            order=waiting_order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price="10.00", quantity=1,
        )
        SellerItemFulfilment.objects.create(order_item=item, seller=seller, status="ready")
        Shipment.objects.create(order=waiting_order, status=Shipment.Status.PROCESSING)
        ready_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery", status=Order.Status.PENDING,
        )
        ready_shipment = Shipment.objects.create(order=ready_order, status=Shipment.Status.PROCESSING)
        delivery_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery", status=Order.Status.PENDING,
        )
        delivery_shipment = Shipment.objects.create(
            order=delivery_order, status=Shipment.Status.OUT_FOR_DELIVERY,
        )
        challenge = ShipmentVerificationChallenge.objects.create(
            shipment=delivery_shipment, purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            code_hash="b" * 64, issued_by=self.staff,
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        ShipmentVerificationEvent.objects.create(
            challenge=challenge, actor=self.staff,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            result="rejected", detail="Verification attempt rejected.",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/shipping/shipments/operations-summary/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["shipments"]["awaiting_seller_handover"], 1)
        self.assertEqual(response.data["shipments"]["ready_for_carrier_pickup"], 1)
        self.assertEqual(response.data["shipments"]["awaiting_customer_verification"], 1)
        self.assertEqual(response.data["verification"]["rejected_today"], 1)
        self.assertNotIn("Summary Seller", str(response.data))

    def test_driver_performance_reports_assignment_outcomes_without_private_customer_data(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import DeliveryPartner, FleetDriver, FleetVehicle, ShipmentAssignment, ShipmentEvent
        partner = DeliveryPartner.objects.create(name="Driver Metrics Partner", code="driver-metrics")
        driver = FleetDriver.objects.create(
            partner=partner, full_name="Metrics Driver", phone="+256700000088",
            licence_number="METRICS-088",
        )
        vehicle = FleetVehicle.objects.create(
            partner=partner, registration_number="UAX 088A", vehicle_type="Motorcycle",
        )
        now = timezone.now()
        first_completed = ShipmentAssignment.objects.create(
            shipment=self.delivered, partner=partner, driver=driver, vehicle=vehicle,
            assigned_by=self.staff, assigned_at=now - timedelta(hours=5),
            released_at=now - timedelta(hours=1), active=False,
        )
        second_completed = ShipmentAssignment.objects.create(
            shipment=self.late_delivered, partner=partner, driver=driver, vehicle=vehicle,
            assigned_by=self.staff, assigned_at=now - timedelta(hours=9),
            released_at=now - timedelta(hours=2), active=False,
        )
        from .models import ShipmentAssignmentEvent
        for assignment in (first_completed, second_completed):
            ShipmentAssignmentEvent.objects.create(
                assignment=assignment, actor=self.staff, action="released",
                detail="Fleet resources released after verified delivery completion.",
            )
        ShipmentAssignment.objects.create(
            shipment=self.overdue, partner=partner, driver=driver, vehicle=vehicle,
            assigned_by=self.staff, active=True,
        )
        ShipmentEvent.objects.create(
            shipment=self.late_delivered,
            event_type=ShipmentEvent.EventType.EXCEPTION,
            title="Driver exception event",
            description="Private customer delivery detail",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/shipping/shipments/operations-summary/")
        self.assertEqual(response.status_code, 200, response.data)
        report = response.data["driver_performance"]
        self.assertEqual(report["driver_count"], 1)
        metrics = report["drivers"][0]
        self.assertEqual(metrics["driver"], "Metrics Driver")
        self.assertEqual(metrics["total_assignments"], 3)
        self.assertEqual(metrics["active_assignments"], 1)
        self.assertEqual(metrics["completed_deliveries"], 2)
        self.assertEqual(metrics["completion_rate_percent"], 66.7)
        self.assertEqual(metrics["scored_deliveries"], 2)
        self.assertEqual(metrics["on_time_deliveries"], 1)
        self.assertEqual(metrics["late_deliveries"], 1)
        self.assertEqual(metrics["on_time_rate_percent"], 50.0)
        self.assertEqual(metrics["delivery_exceptions"], 2)
        self.assertEqual(metrics["completed_last_7_days"], 2)
        self.assertEqual(metrics["average_assignment_hours"], 5.5)
        self.assertNotIn("phone", str(report))
        self.assertNotIn("destination_address", str(report))
        self.assertNotIn("Private customer delivery detail", str(report))


class DeliveryExceptionReviewTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment, ShipmentEvent

        User = get_user_model()
        self.customer = User.objects.create_user(
            username="exception-customer", email="exception-customer@example.test"
        )
        self.staff = User.objects.create_user(
            username="exception-staff", email="exception-staff@example.test", is_staff=True
        )
        grant_division_access(self.staff, "logistics", "supervisor")
        order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.PENDING, shipping_address="Private customer address",
        )
        self.shipment = Shipment.objects.create(
            order=order, destination_address="Private customer address"
        )
        self.event = ShipmentEvent.objects.create(
            shipment=self.shipment,
            event_type=ShipmentEvent.EventType.EXCEPTION,
            title="Delivery address could not be verified",
            description="Private courier details must not be copied to the public review feed.",
        )

    def test_exception_queue_is_staff_only_and_does_not_expose_customer_data(self):
        response = self.client.get("/api/shipping/shipments/exceptions/")
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/shipping/shipments/exceptions/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 1)
        item = response.data["results"][0]
        self.assertEqual(item["event_id"], self.event.pk)
        self.assertEqual(item["review_status"], "open")
        self.assertNotIn("destination_address", str(response.data))
        self.assertNotIn("Private customer address", str(response.data))
        self.assertNotIn("Private courier details", str(response.data))

    def test_escalation_assigns_owner_and_exposes_four_hour_review_sla(self):
        from datetime import timedelta
        from django.utils import timezone
        type(self.event).objects.filter(pk=self.event.pk).update(timestamp=timezone.now() - timedelta(hours=5))
        self.client.force_authenticate(self.staff)
        before = self.client.get("/api/shipping/shipments/exceptions/")
        self.assertTrue(before.data["results"][0]["overdue"])
        self.assertEqual(before.data["overdue_count"], 1)
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/resolve-exception/",
            {"event_id": self.event.pk, "decision": "escalated", "note": "Carrier investigation required."},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["assigned_to"], self.staff.username)
        queue = self.client.get("/api/shipping/shipments/exceptions/")
        item = queue.data["results"][0]
        self.assertEqual(item["assigned_to"], self.staff.username)
        self.assertFalse(item["overdue"])
        self.assertEqual(queue.data["overdue_count"], 0)

    def test_staff_resolution_is_a_separate_audit_record_and_closes_queue_item(self):
        from django.contrib.admin.models import CHANGE, LogEntry
        from django.contrib.contenttypes.models import ContentType
        from .models import ShipmentEvent

        self.client.force_authenticate(self.customer)
        denied = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/resolve-exception/",
            {"event_id": self.event.pk, "decision": "resolved", "note": "Address confirmed."},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.staff)
        invalid = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/resolve-exception/",
            {"event_id": self.event.pk, "decision": "resolved", "note": "No"},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)

        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/resolve-exception/",
            {"event_id": self.event.pk, "decision": "resolved", "note": "Address confirmed with recipient."},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["decision"], "resolved")

        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Delivery address could not be verified")
        with self.assertRaisesMessage(ValueError, "immutable"):
            self.event.save()

        content_type = ContentType.objects.get_for_model(ShipmentEvent)
        audit = LogEntry.objects.get(
            content_type=content_type, object_id=str(self.event.pk), action_flag=CHANGE
        )
        self.assertEqual(audit.user, self.staff)
        self.assertIn("Address confirmed with recipient.", audit.change_message)

        queue = self.client.get("/api/shipping/shipments/exceptions/")
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.data["count"], 0)

        duplicate = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/resolve-exception/",
            {"event_id": self.event.pk, "decision": "resolved", "note": "Resolved again."},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_exception_cannot_be_resolved_through_another_shipment(self):
        from orders.models import Order
        from .models import Shipment

        other_order = Order.objects.create(
            user=self.customer, payment_method="cash_on_delivery",
            status=Order.Status.PENDING,
        )
        other_shipment = Shipment.objects.create(order=other_order)
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            f"/api/shipping/shipments/{other_shipment.pk}/resolve-exception/",
            {"event_id": self.event.pk, "decision": "escalated", "note": "Escalated for review."},
            format="json",
        )
        self.assertEqual(response.status_code, 404)


class ShipmentBoundQrOtpVerificationTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        from datetime import timedelta
        from orders.models import Order
        from users.verification import create_qr_credential
        from users.models import CustomerVerificationCredential
        from .models import Shipment
        User = get_user_model()
        self.customer = User.objects.create_user(
            username="shipment-verify-customer", email="shipment-verify@example.test",
            password="customer-password",
        )
        self.customer.email_verified = True
        self.customer.save(update_fields=["email_verified"])
        self.staff = User.objects.create_user(
            username="shipment-verify-staff", is_staff=True, password="staff-password",
        )
        grant_division_access(self.staff, "logistics", "supervisor")
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.PAID, payment_method="card",
        )
        self.shipment = Shipment.objects.create(
            order=self.order, status=Shipment.Status.OUT_FOR_DELIVERY,
        )
        self.credential, self.qr_image = create_qr_credential(self.customer)
        # Keep the raw token only in this test fixture; production stores only its digest.
        import secrets
        from django.conf import settings
        import hashlib, hmac
        self.raw_qr = secrets.token_urlsafe(32)
        digest = hmac.new(settings.SECRET_KEY.encode(), self.raw_qr.encode(), hashlib.sha256).hexdigest()
        self.credential.token_hash = digest
        self.credential.save(update_fields=["token_hash"])
        self.url = f"/api/shipping/shipments/{self.shipment.pk}/verification/"

    def _issue(self, purpose="delivery"):
        from unittest.mock import patch
        with patch("shipping.verification.deliver_code"):
            return self.client.post(self.url + "request/", {"purpose": purpose}, format="json")

    def test_staff_issues_shipment_bound_code_and_customer_qr_plus_code_verifies_once(self):
        from .models import ShipmentVerificationEvent, ShipmentVerificationChallenge
        from .verification import _digest
        self.client.force_authenticate(self.staff)
        issued = self._issue()
        self.assertEqual(issued.status_code, 201, issued.data)
        challenge = ShipmentVerificationChallenge.objects.get(pk=issued.data["challenge_id"])
        code = "482951"
        challenge.code_hash = _digest(code)
        challenge.save(update_fields=["code_hash"])
        confirmed = self.client.post(
            self.url + "confirm/",
            {"challenge_id": challenge.pk, "code": code, "qr_token": self.raw_qr},
            format="json",
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.assertTrue(confirmed.data["verified"])
        challenge.refresh_from_db()
        self.assertIsNotNone(challenge.consumed_at)
        self.assertEqual(ShipmentVerificationEvent.objects.filter(challenge=challenge, result="verified").count(), 1)
        history = self.client.get(self.url + "history/")
        self.assertEqual(history.status_code, 200, history.data)
        self.assertEqual(len(history.data["results"]), 1)
        self.assertEqual(history.data["results"][0]["result"], "verified")
        self.assertEqual(history.data["results"][0]["performed_by"], self.staff.username)
        replay = self.client.post(
            self.url + "confirm/",
            {"challenge_id": challenge.pk, "code": code, "qr_token": self.raw_qr},
            format="json",
        )
        self.assertEqual(replay.status_code, 409)

    def test_stale_challenge_instance_cannot_consume_same_otp_twice(self):
        from .models import ShipmentVerificationChallenge
        from .verification import _digest, consume_shipment_challenge
        self.client.force_authenticate(self.staff)
        issued = self._issue()
        self.assertEqual(issued.status_code, 201, issued.data)
        stale_instance = ShipmentVerificationChallenge.objects.get(
            pk=issued.data["challenge_id"]
        )
        stale_instance.code_hash = _digest("482951")
        stale_instance.save(update_fields=["code_hash"])

        self.assertTrue(consume_shipment_challenge(
            challenge=stale_instance, code="482951"
        ))
        # Deliberately reuse the original, now-stale Python object.
        self.assertFalse(consume_shipment_challenge(
            challenge=stale_instance, code="482951"
        ))
        persisted = ShipmentVerificationChallenge.objects.get(pk=stale_instance.pk)
        self.assertIsNotNone(persisted.consumed_at)
        self.assertEqual(persisted.attempts, 1)

    def test_challenge_cannot_be_used_for_another_shipment_or_customer(self):
        from orders.models import Order
        from .models import Shipment, ShipmentVerificationChallenge
        self.client.force_authenticate(self.staff)
        issued = self._issue()
        challenge = ShipmentVerificationChallenge.objects.get(pk=issued.data["challenge_id"])
        other_order = Order.objects.create(user=self.customer, status=Order.Status.PAID)
        other_shipment = Shipment.objects.create(order=other_order, status=Shipment.Status.OUT_FOR_DELIVERY)
        response = self.client.post(
            f"/api/shipping/shipments/{other_shipment.pk}/verification/confirm/",
            {"challenge_id": challenge.pk, "code": "123456", "qr_token": self.raw_qr},
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_non_staff_cannot_issue_or_confirm_challenge(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self._issue().status_code, 403)
        self.assertEqual(self.client.post(
            self.url + "confirm/", {"challenge_id": 1, "code": "123456", "qr_token": self.raw_qr},
            format="json",
        ).status_code, 403)

    def test_unverified_customer_email_cannot_receive_challenge(self):
        self.customer.email_verified = False
        self.customer.save(update_fields=["email_verified"])
        self.client.force_authenticate(self.staff)
        response = self._issue()
        self.assertEqual(response.status_code, 409)


    def test_wrong_otp_is_rejected_and_attempt_is_counted(self):
        from .models import ShipmentVerificationChallenge, ShipmentVerificationEvent
        self.client.force_authenticate(self.staff)
        issued = self._issue()
        self.assertEqual(issued.status_code, 201, issued.data)
        challenge = ShipmentVerificationChallenge.objects.get(pk=issued.data["challenge_id"])
        from .verification import _digest
        challenge.code_hash = _digest("482951")
        challenge.save(update_fields=["code_hash"])
        response = self.client.post(
            self.url + "confirm/",
            {"challenge_id": challenge.pk, "code": "000000", "qr_token": self.raw_qr},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        challenge.refresh_from_db()
        self.assertEqual(challenge.attempts, 1)
        self.assertEqual(
            ShipmentVerificationEvent.objects.filter(challenge=challenge, result="rejected").count(), 1
        )

    def test_expired_challenge_cannot_be_confirmed(self):
        from django.utils import timezone
        from datetime import timedelta
        from .models import ShipmentVerificationChallenge
        self.client.force_authenticate(self.staff)
        issued = self._issue()
        self.assertEqual(issued.status_code, 201, issued.data)
        challenge = ShipmentVerificationChallenge.objects.get(pk=issued.data["challenge_id"])
        challenge.expires_at = timezone.now() - timedelta(seconds=1)
        challenge.save(update_fields=["expires_at"])
        response = self.client.post(
            self.url + "confirm/",
            {"challenge_id": challenge.pk, "code": "123456", "qr_token": self.raw_qr},
            format="json",
        )
        self.assertEqual(response.status_code, 409)



class StaffFulfilmentExceptionPanelTests(APITestCase):
    def test_staff_fulfilment_page_includes_exception_review_queue(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(
            username="fulfilment-exception-staff", password="pass12345", is_staff=True
        )
        grant_division_access(user, "logistics", "viewer")
        self.client.force_login(user)
        response = self.client.get("/business-os/fulfilment/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delivery exception review")
        self.assertContains(response, "/api/shipping/shipments/exceptions/")
        self.assertContains(response, "Save review")


class ShipmentVerificationConsoleAccessTests(APITestCase):
    def test_customer_cannot_access_staff_scanner_console(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(username="scanner-customer", password="pass12345")
        self.client.force_login(user)
        response = self.client.get("/business-os/shipment-verification/")
        self.assertEqual(response.status_code, 302)

    def test_staff_can_access_shipment_scanner_console(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(username="scanner-staff", password="pass12345", is_staff=True)
        grant_division_access(user, "logistics", "supervisor")
        self.client.force_login(user)
        response = self.client.get("/business-os/shipment-verification/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Shipment QR & OTP Verification")
        self.assertContains(response, "Start camera scanner")
        self.assertContains(response, "Verify customer + shipment")
        self.assertContains(response, "Complete verified delivery")
        self.assertContains(response, "Record proof & mark delivered")
        self.assertContains(response, "/transition/")

class ETGFleetDispatchAssignmentTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from shipping.models import DeliveryPartner, FleetDriver, FleetVehicle, Shipment
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="dispatch-staff", email="dispatch-staff@example.test", is_staff=True
        )
        from django.contrib.auth.models import Group
        self.staff.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:supervisor"))
        self.customer = User.objects.create_user(
            username="dispatch-customer", email="dispatch-customer@example.test"
        )
        self.partner = DeliveryPartner.objects.create(name="ETG Local Delivery", code="etg-local")
        self.driver = FleetDriver.objects.create(
            partner=self.partner, full_name="Driver One", phone="+256700000001",
            licence_number="UG-DRIVER-001",
        )
        self.vehicle = FleetVehicle.objects.create(
            partner=self.partner, registration_number="UAX 001A",
            vehicle_type="Motorcycle", capacity_kg="80.00",
        )
        self.order = Order.objects.create(user=self.customer, payment_method="cash_on_delivery")
        self.shipment = Shipment.objects.create(order=self.order, status=Shipment.Status.PROCESSING)
        self.client.force_authenticate(self.staff)

    def assign(self, shipment=None, **overrides):
        payload = {
            "partner_id": self.partner.pk,
            "driver_id": self.driver.pk,
            "vehicle_id": self.vehicle.pk,
            "note": "Dispatch allocation for local delivery.",
        }
        payload.update(overrides)
        return self.client.post(
            f"/api/shipping/shipments/{(shipment or self.shipment).pk}/assign/",
            payload, format="json",
        )

    def test_staff_can_assign_partner_driver_and_vehicle_and_view_dispatch_board(self):
        from shipping.models import ShipmentAssignment, ShipmentAssignmentEvent
        response = self.assign()
        self.assertEqual(response.status_code, 201, response.data)
        assignment = ShipmentAssignment.objects.get(shipment=self.shipment, active=True)
        self.assertEqual(assignment.driver, self.driver)
        self.assertEqual(assignment.vehicle, self.vehicle)
        self.assertEqual(ShipmentAssignmentEvent.objects.filter(assignment=assignment, action="assigned").count(), 1)
        board = self.client.get("/api/shipping/shipments/dispatch-board/")
        self.assertEqual(board.status_code, 200)
        row = next(item for item in board.data["results"] if item["shipment_id"] == self.shipment.pk)
        self.assertTrue(row["assigned"])
        self.assertEqual(row["assignment"]["partner"], self.partner.name)
        self.assertEqual(row["assignment"]["driver_id"], self.driver.pk)
        driver_resource = next(item for item in board.data["drivers"] if item["id"] == self.driver.pk)
        vehicle_resource = next(item for item in board.data["vehicles"] if item["id"] == self.vehicle.pk)
        self.assertTrue(driver_resource["active_assignment"])
        self.assertEqual(driver_resource["active_shipment_id"], self.shipment.pk)
        self.assertTrue(vehicle_resource["active_assignment"])
        self.assertEqual(vehicle_resource["active_shipment_id"], self.shipment.pk)
        self.assertIn("priority", row)
        self.assertIn("waiting_hours", row)
        self.assertNotIn("destination_address", str(board.data))
        self.assertNotIn("customer", str(board.data))

    def test_dispatch_board_prioritises_overdue_shipments_before_future_jobs(self):
        from datetime import timedelta
        from django.utils import timezone
        from orders.models import Order
        from shipping.models import Shipment
        today = timezone.localdate()
        self.shipment.estimated_delivery = today - timedelta(days=1)
        self.shipment.save(update_fields=["estimated_delivery"])
        future_order = Order.objects.create(user=self.customer, payment_method="cash_on_delivery")
        future_shipment = Shipment.objects.create(
            order=future_order, status=Shipment.Status.PROCESSING,
            estimated_delivery=today + timedelta(days=2),
        )
        self.assertEqual(self.assign().status_code, 201)
        response = self.client.get("/api/shipping/shipments/dispatch-board/")
        self.assertEqual(response.status_code, 200, response.data)
        rows = response.data["results"]
        self.assertEqual(rows[0]["shipment_id"], self.shipment.pk)
        self.assertEqual(rows[0]["priority"], "Overdue")
        self.assertEqual(rows[1]["shipment_id"], future_shipment.pk)
        self.assertEqual(rows[1]["priority"], "Scheduled")
        driver = next(item for item in response.data["drivers"] if item["id"] == self.driver.pk)
        self.assertTrue(driver["active_assignment"])
        self.assertEqual(driver["active_shipment_id"], self.shipment.pk)

    def test_driver_and_vehicle_cannot_be_double_booked(self):
        from orders.models import Order
        from shipping.models import Shipment
        self.assertEqual(self.assign().status_code, 201)
        other_order = Order.objects.create(user=self.customer, payment_method="cash_on_delivery")
        other_shipment = Shipment.objects.create(order=other_order, status=Shipment.Status.PROCESSING)
        response = self.assign(shipment=other_shipment)
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data["detail"], "The selected driver is already assigned to another active shipment.")

    def test_reassignment_releases_previous_driver_and_vehicle(self):
        from shipping.models import FleetDriver, FleetVehicle, ShipmentAssignment, ShipmentAssignmentEvent
        self.assertEqual(self.assign().status_code, 201)
        replacement_driver = FleetDriver.objects.create(
            partner=self.partner, full_name="Driver Two", phone="+256700000002",
            licence_number="UG-DRIVER-002",
        )
        replacement_vehicle = FleetVehicle.objects.create(
            partner=self.partner, registration_number="UAX 002A", vehicle_type="Van",
        )
        response = self.assign(driver_id=replacement_driver.pk, vehicle_id=replacement_vehicle.pk)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["action"], "reassigned")
        self.assertEqual(ShipmentAssignment.objects.filter(shipment=self.shipment, active=True).count(), 1)
        self.assertEqual(ShipmentAssignment.objects.filter(shipment=self.shipment, active=False).count(), 1)
        self.assertTrue(ShipmentAssignmentEvent.objects.filter(action="reassigned").exists())

    def test_resources_must_belong_to_the_same_partner(self):
        from shipping.models import DeliveryPartner, FleetDriver
        other = DeliveryPartner.objects.create(name="Other Courier", code="other-courier")
        other_driver = FleetDriver.objects.create(
            partner=other, full_name="Other Driver", phone="+256700000003",
            licence_number="UG-DRIVER-003",
        )
        response = self.assign(driver_id=other_driver.pk)
        self.assertEqual(response.status_code, 400)
        self.assertIn("must belong", response.data["detail"])

    def test_only_staff_can_access_dispatch_board_and_assignment(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/shipping/shipments/dispatch-board/").status_code, 403)
        self.assertEqual(self.assign().status_code, 403)

    def test_unscoped_staff_cannot_read_group_shipments_or_logistics_summary(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from shipping.models import Shipment
        unscoped = get_user_model().objects.create_user(
            username="unscoped-shipment-reader",
            email="unscoped-shipment-reader@example.test",
            is_staff=True,
        )
        other_customer = get_user_model().objects.create_user(
            username="other-shipment-customer",
            email="other-shipment-customer@example.test",
        )
        other_order = Order.objects.create(user=other_customer, payment_method="cash_on_delivery")
        Shipment.objects.create(order=other_order, status=Shipment.Status.PROCESSING)
        self.client.force_authenticate(unscoped)
        response = self.client.get("/api/shipping/shipments/")
        self.assertEqual(response.status_code, 200)
        shipment_rows = response.data.get("results", response.data) if isinstance(response.data, dict) else response.data
        self.assertEqual(len(shipment_rows), 0)
        self.assertEqual(
            self.client.get("/api/shipping/shipments/operations-summary/").status_code,
            403,
        )

    def test_dispatch_board_requires_logistics_scope_and_assignment_requires_supervisor(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        unscoped = get_user_model().objects.create_user(
            username="unscoped-logistics", email="unscoped-logistics@example.test", is_staff=True
        )
        self.client.force_authenticate(unscoped)
        self.assertEqual(self.client.get("/api/shipping/shipments/dispatch-board/").status_code, 403)
        viewer = get_user_model().objects.create_user(
            username="logistics-viewer", email="logistics-viewer@example.test", is_staff=True
        )
        viewer.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:viewer"))
        self.client.force_authenticate(viewer)
        self.assertEqual(self.client.get("/api/shipping/shipments/dispatch-board/").status_code, 200)
        self.assertEqual(self.assign().status_code, 403)

    def test_only_processing_or_picked_up_shipments_can_be_assigned(self):
        from shipping.models import Shipment
        self.shipment.status = Shipment.Status.IN_TRANSIT
        self.shipment.save(update_fields=["status"])
        response = self.assign()
        self.assertEqual(response.status_code, 409)


class ETGDriverOperationsPortalTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from shipping.models import DeliveryPartner, FleetDriver, FleetVehicle, Shipment, ShipmentAssignment
        User = get_user_model()
        self.driver_user = User.objects.create_user(username="portal-driver", email="portal-driver@example.test", password="pass12345")
        self.other_user = User.objects.create_user(username="other-driver", email="other-driver@example.test", password="pass12345")
        self.partner = DeliveryPartner.objects.create(name="Portal Courier", code="portal-courier")
        self.driver = FleetDriver.objects.create(partner=self.partner, user=self.driver_user, full_name="Portal Driver", phone="+256700000010", licence_number="PORTAL-001")
        self.vehicle = FleetVehicle.objects.create(partner=self.partner, registration_number="UAX 010A", vehicle_type="Motorcycle")
        customer = User.objects.create_user(username="portal-customer", email="portal-customer@example.test")
        order = Order.objects.create(user=customer, payment_method="cash_on_delivery")
        self.shipment = Shipment.objects.create(order=order, status=Shipment.Status.IN_TRANSIT)
        self.assignment = ShipmentAssignment.objects.create(shipment=self.shipment, partner=self.partner, driver=self.driver, vehicle=self.vehicle, assigned_by=self.driver_user)

    def test_driver_sees_only_their_active_assigned_shipments(self):
        self.client.force_authenticate(self.driver_user)
        response = self.client.get("/api/shipping/shipments/driver/assignments/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["shipment_id"], self.shipment.pk)
        self.assertNotIn("destination_address", str(response.data))
        self.assertNotIn("customer", str(response.data))

    def test_unlinked_account_cannot_view_driver_assignments(self):
        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get("/api/shipping/shipments/driver/assignments/").status_code, 403)

    def test_driver_can_share_location_only_for_their_active_assignment(self):
        from shipping.models import ShipmentLocation
        self.client.force_authenticate(self.driver_user)
        response = self.client.post(f"/api/shipping/shipments/{self.shipment.pk}/driver/location/", {"latitude": 0.315, "longitude": 32.582, "accuracy": 12.5}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(ShipmentLocation.objects.filter(shipment=self.shipment).count(), 1)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.current_latitude, 0.315)
        self.assertEqual(self.shipment.current_longitude, 32.582)

    def test_driver_cannot_share_location_for_another_drivers_shipment(self):
        from shipping.models import ShipmentLocation
        self.client.force_authenticate(self.other_user)
        response = self.client.post(f"/api/shipping/shipments/{self.shipment.pk}/driver/location/", {"latitude": 0.315, "longitude": 32.582}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ShipmentLocation.objects.filter(shipment=self.shipment).count(), 0)

    def test_invalid_coordinates_are_rejected(self):
        from shipping.models import ShipmentLocation
        self.client.force_authenticate(self.driver_user)
        response = self.client.post(f"/api/shipping/shipments/{self.shipment.pk}/driver/location/", {"latitude": 120, "longitude": 32.582}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ShipmentLocation.objects.filter(shipment=self.shipment).count(), 0)

    def test_driver_portal_requires_linked_driver_account(self):
        self.client.force_login(self.driver_user)
        self.assertEqual(self.client.get("/driver/operations/").status_code, 200)
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get("/driver/operations/").status_code, 403)


    def test_assigned_driver_can_advance_next_shipment_stage(self):
        self.client.force_authenticate(self.driver_user)
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/driver/progress/",
            {"status": "picked_up", "note": "Attempt to skip required stage"}, format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["allowed_next_status"], "out_for_delivery")
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, "in_transit")
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/driver/progress/",
            {"status": "out_for_delivery", "note": "Reached final delivery area"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, "out_for_delivery")

    def test_driver_cannot_mark_shipment_delivered_or_skip_a_stage(self):
        self.client.force_authenticate(self.driver_user)
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/driver/progress/",
            {"status": "delivered"}, format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["allowed_next_status"], "out_for_delivery")
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, "in_transit")

    def test_driver_history_returns_only_own_completed_assignments(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import ShipmentAssignment
        now = timezone.now()
        self.shipment.status = "delivered"
        self.shipment.actual_delivery_date = timezone.localdate()
        self.shipment.save(update_fields=["status", "actual_delivery_date"])
        self.assignment.active = False
        self.assignment.assigned_at = now - timedelta(hours=3)
        self.assignment.released_at = now
        self.assignment.save(update_fields=["active", "assigned_at", "released_at"])
        from .models import ShipmentAssignmentEvent
        ShipmentAssignmentEvent.objects.create(
            assignment=self.assignment, actor=self.driver_user, action="released",
            detail="Fleet resources released after verified delivery completion.",
        )
        self.client.force_authenticate(self.driver_user)
        response = self.client.get("/api/shipping/shipments/driver/history/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 1)
        item = response.data["results"][0]
        self.assertEqual(item["shipment_id"], self.shipment.pk)
        self.assertEqual(item["assignment_hours"], 3.0)
        self.assertNotIn("customer", str(response.data))
        self.assertNotIn("destination_address", str(response.data))
        self.client.force_authenticate(self.other_user)
        denied = self.client.get("/api/shipping/shipments/driver/history/")
        self.assertEqual(denied.status_code, 403)

    def test_unassigned_driver_cannot_change_shipment_progress(self):
        self.client.force_authenticate(self.other_user)
        response = self.client.post(
            f"/api/shipping/shipments/{self.shipment.pk}/driver/progress/",
            {"status": "out_for_delivery"}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, "in_transit")


class ManualDeliveryAssessmentPermissionTests(APITestCase):
    def test_assessment_request_and_acceptance_require_login(self):
        self.assertEqual(
            self.client.post("/api/shipping/manual-delivery-assessments/", {}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post("/api/shipping/manual-delivery-assessments/999/accept/", {}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_review_requires_logistics_supervisor_not_generic_staff(self):
        from django.contrib.auth import get_user_model
        staff = get_user_model().objects.create_user(
            username="manual-review-unscoped", is_staff=True
        )
        self.client.force_authenticate(staff)
        response = self.client.post(
            "/api/shipping/manual-delivery-assessments/999/review/",
            {"decision": "approve", "note": "Reviewing delivery request."},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_inactive_logistics_supervisor_cannot_review_assessment(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        supervisor = get_user_model().objects.create_user(
            username="manual-review-inactive", is_staff=True, is_active=False
        )
        supervisor.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:supervisor"))
        self.client.force_authenticate(supervisor)
        response = self.client.post(
            "/api/shipping/manual-delivery-assessments/999/review/",
            {"decision": "approve", "note": "Reviewing delivery request."},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_manual_assessment_rejects_malformed_identifier_types(self):
        from django.contrib.auth import get_user_model
        customer = get_user_model().objects.create_user(
            username="manual-assessment-customer", is_active=True
        )
        self.client.force_authenticate(customer)
        for payload in (
            {"seller_id": [], "delivery_location_id": 1},
            {"seller_id": 1, "delivery_location_id": {}},
            {"seller_id": True, "delivery_location_id": 1},
            {"seller_id": "1.5", "delivery_location_id": 1},
            {"seller_id": "١", "delivery_location_id": 1},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/shipping/manual-delivery-assessments/", payload, format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)

    def test_inactive_customer_cannot_list_or_accept_manual_assessment(self):
        from django.contrib.auth import get_user_model
        customer = get_user_model().objects.create_user(
            username="manual-assessment-inactive", is_active=False
        )
        self.client.force_authenticate(customer)
        listing = self.client.get("/api/shipping/manual-delivery-assessments/")
        accepting = self.client.post(
            "/api/shipping/manual-delivery-assessments/999/accept/", {}, format="json"
        )
        cancelling = self.client.post(
            "/api/shipping/manual-delivery-assessments/999/cancel/", {}, format="json"
        )
        self.assertEqual(listing.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(accepting.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(cancelling.status_code, status.HTTP_403_FORBIDDEN)

    def test_logistics_viewer_cannot_review_manual_assessment(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        viewer = get_user_model().objects.create_user(
            username="manual-review-viewer", is_staff=True
        )
        viewer.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:viewer"))
        self.client.force_authenticate(viewer)
        response = self.client.post(
            "/api/shipping/manual-delivery-assessments/999/review/",
            {"decision": "approve", "note": "Reviewing delivery request."},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class CustomerDeliveryLocationInputValidationTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user(username="location-validation-customer")
        self.client.force_authenticate(self.user)
        self.url = "/api/shipping/delivery-locations/"

    def test_saved_location_rejects_control_characters_in_label_and_address(self):
        for field, value in (("label", "Home" + chr(10) + "Address"), ("address", "Kampala\x00 Central")):
            with self.subTest(field=field):
                response = self.client.post(self.url, {"label": "Home", "address": "Kampala Central", field: value}, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)

    def test_saved_location_trims_text_and_rejects_blank_address(self):
        response = self.client.post(self.url, {"label": "  Home  ", "address": "  Kampala Central  "}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["label"], "Home")
        self.assertEqual(response.data["address"], "Kampala Central")
        blank = self.client.post(self.url, {"address": "   "}, format="json")
        self.assertEqual(blank.status_code, status.HTTP_400_BAD_REQUEST, blank.data)


class ShippingPaginationOrderingTests(APITestCase):
    def test_shipping_zone_and_shipment_lists_have_deterministic_ordering(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group

        with warnings.catch_warnings():
            warnings.simplefilter("error", UnorderedObjectListWarning)
            zones = self.client.get("/api/shipping/zones/")
            self.assertEqual(zones.status_code, 200)

            staff = get_user_model().objects.create_user(
                username="pagination-logistics-staff",
                is_staff=True,
            )
            staff.groups.add(
                Group.objects.create(name="ETG:DIVISION:logistics:viewer")
            )
            self.client.force_authenticate(staff)
            shipments = self.client.get("/api/shipping/shipments/")
            self.assertEqual(shipments.status_code, 200)
