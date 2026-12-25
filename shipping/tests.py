from rest_framework import status
from rest_framework.test import APITestCase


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


class ShipmentFulfilmentStateMachineTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from orders.models import Order
        from .models import Shipment

        User = get_user_model()
        self.customer = User.objects.create_user(username="fulfilment-customer", email="fulfilment-customer@example.test")
        self.staff = User.objects.create_user(username="fulfilment-staff", email="fulfilment-staff@example.test", is_staff=True)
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
        response = self.transition(Shipment.Status.DELIVERED)
        self.assertEqual(response.status_code, 200)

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

    def test_unpaid_online_order_cannot_be_prepared(self):
        self.order.payment_method = "mtn_momo"
        self.order.save(update_fields=["payment_method", "updated_at"])
        response = self.client.post(
            f"/api/shipping/seller-fulfilments/{self.fulfilment.pk}/transition/",
            {"status": "accepted"}, format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.fulfilment.refresh_from_db()
        self.assertEqual(self.fulfilment.status, "pending")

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

    def test_staff_delivery_records_immutable_proof_and_notifies_customer(self):
        from shipping.models import Shipment, DeliveryProof
        from notifications.models import Notification
        self.advance_to_out_for_delivery()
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
        with self.assertRaisesMessage(ValueError, "valid delivery method"):
            transition_shipment(
                self.shipment.pk, Shipment.Status.DELIVERED, self.staff,
                delivery_proof={"recipient_name": "Someone", "method": "unknown"},
            )
