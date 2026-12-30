from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APITestCase
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone

from catalog.models import Category, Product, StockMovement
from orders.models import Order, RefundRequest


User = get_user_model()


class MarketplaceCheckoutTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=self.user)
        category = Category.objects.create(name="Electronics", slug="electronics")
        self.product = Product.objects.create(
            name="Test phone",
            slug="test-phone",
            category=category,
            sku="TEST-PHONE-001",
            price="100000.00",
            currency="UGX",
            stock_quantity=5,
            status=Product.Status.ACTIVE,
        )


    def create_verified_seller_quote(self, seller, fee="3500.00"):
        from shipping.models import CustomerDeliveryLocation, DeliveryQuote, DeliveryTariff
        verifier = User.objects.create_superuser(
            username="checkout-delivery-verifier",
            email="checkout-delivery-verifier@example.test",
            password="Strong-test-password-123",
        )
        seller.store_address = "Seller collection point, Kampala"
        seller.store_latitude = Decimal("0.300000")
        seller.store_longitude = Decimal("32.500000")
        seller.save()
        # A location edit invalidates verification; the reviewer verifies the
        # saved point in a separate action, matching the real workflow.
        seller.store_location_verified = True
        seller.store_location_verified_at = timezone.now()
        seller.store_location_verified_by = verifier
        seller.save()
        location = CustomerDeliveryLocation.objects.create(
            user=self.user, label="Checkout", address="Nabiganda",
            latitude=Decimal("0.400000"), longitude=Decimal("32.600000"),
            gps_consent=True,
        )
        tariff = DeliveryTariff.objects.create(
            name="Checkout seller tariff",
            currency="UGX",
            base_fee=Decimal(fee),
            rate_per_km=Decimal("0.00"),
            minimum_fee=Decimal(fee),
            max_service_distance_km=Decimal("50.000"),
            active=True,
        )
        return DeliveryQuote.objects.create(
            customer=self.user, seller=seller, delivery_location=location,
            tariff=tariff,
            origin_latitude=seller.store_latitude,
            origin_longitude=seller.store_longitude,
            destination_latitude=location.latitude,
            destination_longitude=location.longitude,
            distance_km=Decimal("5.000"), duration_seconds=900,
            currency="UGX", base_fee_snapshot=Decimal(fee),
            rate_per_km_snapshot=Decimal("0.00"),
            minimum_fee_snapshot=Decimal(fee), fee=Decimal(fee),
            routing_provider="test",
            expires_at=timezone.now() + timedelta(minutes=15),
        )

    def test_checkout_ignores_client_supplied_shipping_and_tax(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 2}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
                "shipping_fee": "-500000",
                "tax": "-200000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(str(order.subtotal), "200000.00")
        self.assertEqual(str(order.shipping_fee), "0.00")
        self.assertEqual(str(order.tax), "0.00")
        self.assertEqual(str(order.total), "200000.00")

    def test_duplicate_cart_lines_cannot_oversell_combined_stock(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [
                    {"product_id": self.product.pk, "quantity": 4},
                    {"product_id": self.product.pk, "quantity": 2},
                ],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Not enough stock", response.data["detail"])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 5)
        self.assertEqual(Order.objects.count(), 0)

    def test_duplicate_cart_lines_are_merged_into_one_reserved_order_item(self):
        from orders.models import StockReservation
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [
                    {"product_id": self.product.pk, "quantity": 2},
                    {"product_id": self.product.pk, "quantity": 3},
                ],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.items.count(), 1)
        item = order.items.get()
        self.assertEqual(item.quantity, 5)
        reservation = StockReservation.objects.get(order_item=item)
        self.assertEqual(reservation.quantity, 5)
        self.assertEqual(reservation.state, StockReservation.State.ACTIVE)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)
        movement = StockMovement.objects.get(
            product=self.product, movement_type=StockMovement.MovementType.ORDER_RESERVED
        )
        self.assertEqual(movement.quantity_delta, -5)
        self.assertEqual(movement.quantity_before, 5)
        self.assertEqual(movement.quantity_after, 0)
        self.assertEqual(movement.source_reference, f"order_item:{item.pk}")

    def test_platform_owned_product_can_be_checked_out(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.items.get().seller_name, "Enock Shopping Center")

    def test_checkout_notifies_seller_and_gates_online_preparation(self):
        from notifications.models import Notification
        from sellers.models import SellerProfile
        seller_user = User.objects.create_user(
            username="checkout-seller-notify", email="checkout-seller-notify@example.test"
        )
        seller = SellerProfile.objects.create(
            user=seller_user, store_name="Checkout Seller Notify",
            store_slug="checkout-seller-notify", status=SellerProfile.Status.VERIFIED,
        )
        quote = self.create_verified_seller_quote(seller)
        self.product.seller = seller
        self.product.save(update_fields=["seller"])
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 2}],
                "shipping_address": "Nabiganda", "shipping_country": "Uganda",
                "payment_method": "mtn_momo",
                "delivery_quote_references": [str(quote.reference)],
            }, format="json",
        )
        self.assertEqual(response.status_code, 201)
        notice = Notification.objects.get(user=seller_user, related_type="seller_item_fulfilment")
        self.assertEqual(notice.notification_type, "order")
        self.assertIn("Preparation unlocks after verified payment", notice.message)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.shipping_fee, Decimal("3500.00"))
        self.assertEqual(order.total, Decimal("203500.00"))
        self.assertEqual(len(response.data["delivery_legs"]), 1)
        self.assertEqual(response.data["delivery_legs"][0]["fee"], "3500.00")


    def test_marketplace_seller_checkout_requires_a_valid_delivery_quote(self):
        from sellers.models import SellerProfile
        seller_user = User.objects.create_user(
            username="checkout-seller-no-quote",
            email="checkout-seller-no-quote@example.test",
        )
        seller = SellerProfile.objects.create(
            user=seller_user,
            store_name="Checkout Seller No Quote",
            store_slug="checkout-seller-no-quote",
            status=SellerProfile.Status.VERIFIED,
        )
        self.product.seller = seller
        self.product.save(update_fields=["seller"])
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_rejects_unsupported_payment_method(self):
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
                "payment_method": "unapproved-provider",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)


    def test_customer_cannot_edit_order_after_checkout(self):
        checkout = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
            },
            format="json",
        )
        self.assertEqual(checkout.status_code, 201)
        order_id = checkout.data["id"]

        response = self.client.patch(
            reverse("orders-detail", kwargs={"pk": order_id}),
            {"shipping_address": "Changed address", "status": Order.Status.PAID},
            format="json",
        )
        self.assertEqual(response.status_code, 405)

        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.shipping_address, "Nabiganda")
        self.assertEqual(order.status, Order.Status.PENDING)


    def test_customer_cannot_list_retrieve_or_cancel_another_customers_order(self):
        from decimal import Decimal

        other_user = User.objects.create_user(
            username="private-order-owner",
            email="private-order-owner@example.test",
            password="Strong-test-password-123",
        )
        private_order = Order.objects.create(
            user=other_user,
            status=Order.Status.PENDING,
            currency="UGX",
            subtotal=Decimal("10000.00"),
            total=Decimal("10000.00"),
            shipping_address="Private customer address",
            shipping_country="Uganda",
            payment_method="cash_on_delivery",
        )

        listing = self.client.get(reverse("orders-list"))
        detail = self.client.get(
            reverse("orders-detail", kwargs={"pk": private_order.pk})
        )
        cancel = self.client.post(
            reverse("orders-cancel", kwargs={"pk": private_order.pk})
        )

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(cancel.status_code, 404)
        self.assertNotIn(
            private_order.pk,
            [row["id"] for row in listing.data.get("results", listing.data)],
        )
        private_order.refresh_from_db()
        self.assertEqual(private_order.status, Order.Status.PENDING)


class MarketplaceCartTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="cartbuyer",
            email="cartbuyer@example.com",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(user=self.user)
        category = Category.objects.create(name="Home", slug="home")
        self.product = Product.objects.create(
            name="Test lamp",
            slug="test-lamp",
            category=category,
            sku="TEST-LAMP-001",
            price="25000.00",
            currency="UGX",
            stock_quantity=3,
            status=Product.Status.ACTIVE,
        )

    def test_active_product_can_be_added_to_cart(self):
        response = self.client.post(
            reverse("cart-add"),
            {"product_id": self.product.pk, "quantity": 2},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"][0]["quantity"], 2)

    def test_non_numeric_quantity_returns_validation_error(self):
        response = self.client.post(
            reverse("cart-add"),
            {"product_id": self.product.pk, "quantity": "two"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class CustomerRefundRequestTests(APITestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from orders.models import OrderItem
        self.customer = User.objects.create_user(
            username="refund-customer", email="refund-customer@example.test",
            password="Strong-test-password-123",
        )
        self.other = User.objects.create_user(
            username="other-refund-customer", email="other-refund@example.test",
        )
        self.staff = User.objects.create_superuser(
            username="refund-reviewer", email="refund-reviewer@example.test",
            password="Strong-test-password-123",
        )
        self.unscoped_staff = User.objects.create_user(
            username="refund-unscoped-staff", email="refund-unscoped@example.test",
            is_staff=True,
        )
        self.finance_viewer = User.objects.create_user(
            username="refund-finance-viewer", email="refund-finance-viewer@example.test",
            is_staff=True,
        )
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        viewer_group, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "viewer")
        )
        supervisor_group, _ = Group.objects.get_or_create(
            name=division_group_name("finance", "supervisor")
        )
        self.finance_viewer.groups.add(viewer_group)
        self.finance_reviewer = User.objects.create_user(
            username="refund-finance-reviewer", email="refund-finance-reviewer@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.finance_independent = User.objects.create_user(
            username="refund-finance-independent", email="refund-finance-independent@example.test",
            password="Strong-test-password-123", is_staff=True,
        )
        self.finance_reviewer.groups.add(supervisor_group)
        self.finance_independent.groups.add(supervisor_group)
        category = Category.objects.create(name="Refund Items", slug="refund-items")
        product = Product.objects.create(
            name="Refund test item", slug="refund-test-item", category=category,
            sku="REFUND-ITEM-001", price=Decimal("10000.00"), currency="UGX",
            stock_quantity=2, status=Product.Status.ACTIVE,
        )
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            currency="UGX", subtotal=Decimal("20000.00"),
            total=Decimal("20000.00"), payment_method="cash_on_delivery",
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=product, product_name=product.name,
            unit_price=Decimal("10000.00"), quantity=2,
        )
        self.client.force_authenticate(self.customer)

    def test_refund_model_rejects_zero_or_negative_amounts(self):
        for amount in (Decimal("0.00"), Decimal("-0.01")):
            with self.subTest(amount=amount):
                refund = RefundRequest(
                    order_item=self.item,
                    customer=self.customer,
                    requested_amount=amount,
                    reason="Invalid refund amount",
                )
                with self.assertRaises(ValidationError):
                    refund.full_clean()

    def test_customer_can_request_partial_refund_for_own_delivered_cod_item(self):
        response = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "5000.00", "reason": "Item arrived damaged"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(response.data["order_id"], self.order.pk)
        self.assertEqual(response.data["events"][0]["action"], "customer_submitted")

    def test_customer_cannot_request_refund_for_another_customers_item(self):
        from orders.models import OrderItem
        from decimal import Decimal
        other_order = Order.objects.create(
            user=self.other, status=Order.Status.DELIVERED,
            currency="UGX", total=Decimal("10000.00"),
            payment_method="cash_on_delivery",
        )
        other_item = OrderItem.objects.create(
            order=other_order, product=self.item.product,
            product_name=self.item.product_name,
            unit_price=self.item.unit_price, quantity=1,
        )
        response = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": other_item.pk, "requested_amount": "1000.00", "reason": "Wrong item"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_customer_refund_reason_is_bounded(self):
        response = self.client.post(
            reverse("refund-requests-list"),
            {
                "order_item": self.item.pk,
                "requested_amount": "1000.00",
                "reason": "x" * 1001,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_customer_cannot_request_more_than_remaining_item_value(self):
        response = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "20000.01", "reason": "Full item refund requested"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_pending_request_reserves_amount_against_duplicate_requests(self):
        first = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "15000.00", "reason": "First refund request"},
            format="json",
        )
        second = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "6000.00", "reason": "Second refund request"},
            format="json",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)

    def test_customer_cannot_approve_own_request(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        response = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "approve"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_finance_review_requires_customer_visible_note_for_approval_and_rejection(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.staff)
        url = reverse("refund-requests-review", kwargs={"pk": created.data["id"]})
        empty_approval = self.client.post(url, {"decision": "approve", "review_note": "  "}, format="json")
        self.assertEqual(empty_approval.status_code, 400)
        short_rejection = self.client.post(url, {"decision": "reject", "review_note": "No"}, format="json")
        self.assertEqual(short_rejection.status_code, 400)
        refund = RefundRequest.objects.get(pk=created.data["id"])
        self.assertEqual(refund.status, RefundRequest.Status.PENDING)
        self.assertEqual(refund.events.count(), 1)

    def test_finance_review_note_is_bounded(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "approve", "review_note": "x" * 1001},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        refund = RefundRequest.objects.get(pk=created.data["id"])
        self.assertEqual(refund.status, RefundRequest.Status.PENDING)

    def test_customer_is_notified_when_finance_approves_refund(self):
        from notifications.models import Notification
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "approve", "review_note": "Evidence checked; awaiting provider refund."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        notice = Notification.objects.get(user=self.customer, related_type="refund_request", related_id=created.data["id"])
        self.assertIn("approved", notice.title.lower())
        self.assertIn("awaiting provider refund", notice.message.lower())

    def test_customer_is_notified_when_finance_rejects_refund(self):
        from notifications.models import Notification
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "reject", "review_note": "The supplied evidence does not support this claim."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        notice = Notification.objects.get(user=self.customer, related_type="refund_request", related_id=created.data["id"])
        self.assertIn("declined", notice.title.lower())
        self.assertIn("does not support this claim", notice.message)

    def test_staff_approval_does_not_mark_refund_as_paid(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "approve", "review_note": "Evidence checked; awaiting provider refund."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "approved")
        self.assertEqual(response.data["reviewed_by"], self.staff.pk)
        self.assertIsNotNone(response.data["reviewed_at"])
        self.assertEqual(response.data["events"][-1]["action"], "staff_review")
        self.assertEqual(response.data["events"][-1]["actor_username"], self.staff.username)

    def test_unscoped_staff_cannot_view_all_refunds_or_review_one(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.unscoped_staff)
        listing = self.client.get(reverse("refund-requests-list"))
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data["results"]), 0)
        review = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "approve", "review_note": "Reviewed"},
            format="json",
        )
        self.assertEqual(review.status_code, 403)

    def test_finance_viewer_can_read_refunds_but_cannot_review(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.client.force_authenticate(self.finance_viewer)
        listing = self.client.get(reverse("refund-requests-list"))
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data["results"]), 1)
        review = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "approve", "review_note": "Reviewed"},
            format="json",
        )
        self.assertEqual(review.status_code, 403)


    def test_unrelated_customer_cannot_list_retrieve_or_filter_another_customers_refund(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        refund_id = created.data["id"]

        self.client.force_authenticate(self.other)
        listing = self.client.get(reverse("refund-requests-list"))
        filtered = self.client.get(
            reverse("refund-requests-list"), {"order_id": self.order.pk}
        )
        detail = self.client.get(
            reverse("refund-requests-detail", kwargs={"pk": refund_id})
        )

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data["results"]), 0)
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(len(filtered.data["results"]), 0)
        self.assertEqual(detail.status_code, 404)

    def test_invalid_order_filter_does_not_expand_refund_visibility(self):
        self.client.force_authenticate(self.other)
        for value in ("not-an-order-id", "0", "-1"):
            with self.subTest(order_id=value):
                response = self.client.get(
                    reverse("refund-requests-list"), {"order_id": value}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data["results"]), 0)

    def _create_rejected_refund_and_open_dispute(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.client.force_authenticate(self.finance_reviewer)
        reviewed = self.client.post(
            reverse("refund-requests-review", kwargs={"pk": created.data["id"]}),
            {"decision": "reject", "review_note": "Evidence does not support refund"},
            format="json",
        )
        self.assertEqual(reviewed.status_code, 200)
        self.client.force_authenticate(self.customer)
        disputed = self.client.post(
            reverse("refund-requests-dispute", kwargs={"pk": created.data["id"]}),
            {"reason": "I disagree with the decision and provide more context."},
            format="json",
        )
        self.assertEqual(disputed.status_code, 201)
        return created.data["id"]

    def test_customer_can_dispute_a_reviewed_refund_decision(self):
        refund_id = self._create_rejected_refund_and_open_dispute()
        self.client.force_authenticate(self.customer)
        response = self.client.get(reverse("refund-requests-detail", kwargs={"pk": refund_id}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["dispute"]["status"], "submitted")
        self.assertEqual(len(response.data["dispute"]["events"]), 1)

    def test_original_refund_decision_maker_cannot_resolve_dispute(self):
        refund_id = self._create_rejected_refund_and_open_dispute()
        self.client.force_authenticate(self.finance_reviewer)
        response = self.client.post(
            reverse("refund-requests-resolve-dispute", kwargs={"pk": refund_id}),
            {"outcome": "customer_upheld", "resolution_note": "Independent review supports customer"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_independent_finance_supervisor_can_uphold_customer_and_approve_refund(self):
        refund_id = self._create_rejected_refund_and_open_dispute()
        self.client.force_authenticate(self.finance_independent)
        response = self.client.post(
            reverse("refund-requests-resolve-dispute", kwargs={"pk": refund_id}),
            {"outcome": "customer_upheld", "resolution_note": "Additional evidence supports the customer"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "approved")
        self.assertEqual(response.data["reviewed_by"], self.finance_reviewer.pk)
        self.assertEqual(response.data["dispute"]["status"], "customer_upheld")
        self.assertEqual(response.data["dispute"]["resolved_by_username"], "refund-finance-independent")
        self.assertEqual(response.data["dispute"]["events"][-1]["action"], "independent_finance_resolution")

    def test_independent_finance_can_uphold_original_rejection_without_changing_refund(self):
        refund_id = self._create_rejected_refund_and_open_dispute()
        self.client.force_authenticate(self.finance_independent)
        response = self.client.post(
            reverse("refund-requests-resolve-dispute", kwargs={"pk": refund_id}),
            {"outcome": "finance_upheld", "resolution_note": "Original decision remains supported by the evidence"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "rejected")
        self.assertEqual(response.data["dispute"]["status"], "finance_upheld")
        repeated = self.client.post(
            reverse("refund-requests-resolve-dispute", kwargs={"pk": refund_id}),
            {"outcome": "customer_upheld", "resolution_note": "Attempt second resolution"},
            format="json",
        )
        self.assertEqual(repeated.status_code, 409)

    def test_dispute_resolution_rejects_non_text_fields_without_changing_dispute(self):
        refund_id = self._create_rejected_refund_and_open_dispute()
        self.client.force_authenticate(self.finance_independent)
        url = reverse("refund-requests-resolve-dispute", kwargs={"pk": refund_id})
        for payload in (
            {"outcome": ["customer_upheld"], "resolution_note": "Valid explanation text"},
            {"outcome": "customer_upheld", "resolution_note": ["not", "plain", "text"]},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(url, payload, format="json")
                self.assertEqual(response.status_code, 400)
        refund = RefundRequest.objects.get(pk=refund_id)
        self.assertEqual(refund.status, RefundRequest.Status.REJECTED)
        self.assertEqual(refund.dispute.status, "submitted")
        self.assertEqual(refund.dispute.events.count(), 1)

    def test_non_finance_staff_cannot_resolve_refund_dispute(self):
        refund_id = self._create_rejected_refund_and_open_dispute()
        self.client.force_authenticate(self.unscoped_staff)
        response = self.client.post(
            reverse("refund-requests-resolve-dispute", kwargs={"pk": refund_id}),
            {"outcome": "finance_upheld", "resolution_note": "No permission for this action"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_customer_cannot_dispute_pending_refund_or_open_duplicate_dispute(self):
        created = self.client.post(
            reverse("refund-requests-list"),
            {"order_item": self.item.pk, "requested_amount": "1000.00", "reason": "Item not as described"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        pending = self.client.post(
            reverse("refund-requests-dispute", kwargs={"pk": created.data["id"]}),
            {"reason": "I disagree with this decision"},
            format="json",
        )
        self.assertEqual(pending.status_code, 409)
        refund_id = self._create_rejected_refund_and_open_dispute()
        duplicate = self.client.post(
            reverse("refund-requests-dispute", kwargs={"pk": refund_id}),
            {"reason": "I am submitting another dispute"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_customer_can_filter_refund_history_to_one_order(self):
        from orders.models import RefundRequest, OrderItem
        from decimal import Decimal
        RefundRequest.objects.create(
            order_item=self.item, customer=self.customer,
            requested_amount=Decimal("1000.00"), reason="First order refund",
        )
        second_order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            currency="UGX", total=Decimal("10000.00"),
            payment_method="cash_on_delivery",
        )
        second_item = OrderItem.objects.create(
            order=second_order, product=self.item.product,
            product_name=self.item.product_name,
            unit_price=self.item.unit_price, quantity=1,
        )
        RefundRequest.objects.create(
            order_item=second_item, customer=self.customer,
            requested_amount=Decimal("500.00"), reason="Second order refund",
        )
        response = self.client.get(
            reverse("refund-requests-list"), {"order_id": self.order.pk}
        )
        self.assertEqual(response.status_code, 200)
        rows = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["order_id"], self.order.pk)

    def test_customer_order_filter_does_not_expose_another_customers_refund(self):
        from orders.models import RefundRequest, OrderItem
        other_order = Order.objects.create(
            user=self.other, status=Order.Status.DELIVERED,
            currency="UGX", total=Decimal("10000.00"),
            payment_method="cash_on_delivery",
        )
        other_item = OrderItem.objects.create(
            order=other_order, product=self.item.product,
            product_name=self.item.product_name,
            unit_price=self.item.unit_price, quantity=1,
        )
        RefundRequest.objects.create(
            order_item=other_item, customer=self.other,
            requested_amount=Decimal("500.00"), reason="Private other customer refund",
        )
        response = self.client.get(
            reverse("refund-requests-list"), {"order_id": other_order.pk}
        )
        self.assertEqual(response.status_code, 200)
        rows = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertEqual(rows, [])

    def test_invalid_order_filter_returns_no_refund_records(self):
        response = self.client.get(
            reverse("refund-requests-list"), {"order_id": "not-an-order"}
        )
        self.assertEqual(response.status_code, 200)
        rows = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertEqual(rows, [])



class StockReservationLifecycleTests(APITestCase):
    def setUp(self):
        from django.utils import timezone
        from datetime import timedelta
        self.now = timezone.now()
        self.user = User.objects.create_user(
            username="reservation-buyer",
            email="reservation-buyer@example.test",
            password="Strong-test-password-123",
        )
        category = Category.objects.create(name="Reservation Goods", slug="reservation-goods")
        self.product = Product.objects.create(
            name="Reserved device", slug="reserved-device", category=category,
            sku="RESERVED-DEVICE-001", price="100000.00", currency="UGX",
            stock_quantity=5, status=Product.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

    def checkout(self, payment_method):
        return self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
                "payment_method": payment_method,
            },
            format="json",
        )

    def test_online_checkout_creates_expiring_active_reservation(self):
        from datetime import timedelta
        from orders.models import StockReservation
        response = self.checkout("mtn_momo")
        self.assertEqual(response.status_code, 201)
        reservation = StockReservation.objects.get(order_item__order_id=response.data["id"])
        self.assertEqual(reservation.state, StockReservation.State.ACTIVE)
        self.assertIsNotNone(reservation.expires_at)
        self.assertGreater(reservation.expires_at, self.now)
        self.assertLessEqual(reservation.expires_at, self.now + timedelta(minutes=31))

    def test_cod_checkout_reservation_does_not_expire(self):
        from orders.models import StockReservation
        response = self.checkout("cash_on_delivery")
        self.assertEqual(response.status_code, 201)
        reservation = StockReservation.objects.get(order_item__order_id=response.data["id"])
        self.assertIsNone(reservation.expires_at)

    def test_expired_online_order_without_payment_releases_stock_once(self):
        from datetime import timedelta
        from orders.models import StockReservation, StockReservationEvent
        from orders.stock import expire_stock_reservations
        response = self.checkout("card")
        order_id = response.data["id"]
        reservation = StockReservation.objects.get(order_item__order_id=order_id)
        reservation.expires_at = self.now - timedelta(minutes=1)
        reservation.save(update_fields=["expires_at", "updated_at"])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

        first = expire_stock_reservations(now=self.now)
        second = expire_stock_reservations(now=self.now)
        self.product.refresh_from_db()
        reservation.refresh_from_db()
        order = Order.objects.get(pk=order_id)
        self.assertEqual(first, 1)
        self.assertEqual(second, 0)
        self.assertEqual(self.product.stock_quantity, 5)
        self.assertEqual(reservation.state, StockReservation.State.RELEASED)
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(StockReservationEvent.objects.filter(
            reservation=reservation, event_type=StockReservationEvent.EventType.RELEASED
        ).count(), 1)
        movement = StockMovement.objects.get(
            product=self.product, movement_type=StockMovement.MovementType.RESERVATION_RELEASED
        )
        self.assertEqual(movement.quantity_delta, 1)
        self.assertEqual(movement.quantity_before, 4)
        self.assertEqual(movement.quantity_after, 5)
        self.assertEqual(movement.source_reference, f"order_item:{reservation.order_item_id}")

    def test_created_or_pending_payment_is_never_auto_released(self):
        from datetime import timedelta
        from orders.models import StockReservation
        from payments.models import Payment
        from orders.stock import expire_stock_reservations
        for status_value in (Payment.Status.CREATED, Payment.Status.PENDING):
            with self.subTest(payment_status=status_value):
                response = self.checkout("mtn_momo")
                order = Order.objects.get(pk=response.data["id"])
                reservation = StockReservation.objects.get(order_item__order=order)
                reservation.expires_at = self.now - timedelta(minutes=1)
                reservation.save(update_fields=["expires_at", "updated_at"])
                Payment.objects.create(
                    order=order, user=self.user, provider="mtn_momo",
                    amount=order.total, currency=order.currency, status=status_value,
                )
                self.assertEqual(expire_stock_reservations(now=self.now), 0)
                reservation.refresh_from_db()
                self.assertEqual(reservation.state, StockReservation.State.ACTIVE)
                self.assertEqual(order.status, Order.Status.PENDING)

    def test_provider_confirmed_failed_payment_can_release_expired_stock(self):
        from datetime import timedelta
        from orders.models import StockReservation
        from payments.models import Payment
        from orders.stock import expire_stock_reservations
        response = self.checkout("mtn_momo")
        order = Order.objects.get(pk=response.data["id"])
        reservation = StockReservation.objects.get(order_item__order=order)
        reservation.expires_at = self.now - timedelta(minutes=1)
        reservation.save(update_fields=["expires_at", "updated_at"])
        Payment.objects.create(
            order=order, user=self.user, provider="mtn_momo",
            amount=order.total, currency=order.currency, status=Payment.Status.FAILED,
        )
        self.assertEqual(expire_stock_reservations(now=self.now), 1)
        reservation.refresh_from_db()
        self.assertEqual(reservation.state, StockReservation.State.RELEASED)

    def test_cod_is_never_auto_expired(self):
        from orders.models import StockReservation
        from orders.stock import expire_stock_reservations
        response = self.checkout("cash_on_delivery")
        order = Order.objects.get(pk=response.data["id"])
        reservation = StockReservation.objects.get(order_item__order=order)
        self.assertIsNone(reservation.expires_at)
        self.assertEqual(expire_stock_reservations(now=self.now), 0)
        reservation.refresh_from_db()
        self.assertEqual(reservation.state, StockReservation.State.ACTIVE)



class CashOnDeliveryReservationCompletionTests(APITestCase):
    def test_admin_delivery_confirmation_consumes_cod_reservation(self):
        from decimal import Decimal
        from django.contrib import admin
        from django.test import RequestFactory
        from django.contrib.messages.storage.fallback import FallbackStorage
        from orders.admin import OrderAdmin
        from orders.models import OrderItem, StockReservation, StockReservationEvent

        staff = User.objects.create_superuser(
            username="cod-reservation-admin",
            email="cod-reservation-admin@example.test",
            password="Strong-test-password-123",
        )
        buyer = User.objects.create_user(username="cod-reservation-buyer")
        category = Category.objects.create(name="COD Reserve", slug="cod-reserve")
        product = Product.objects.create(
            name="COD reserved item", slug="cod-reserved-item",
            category=category, sku="COD-RESERVED-001",
            price=Decimal("20000.00"), currency="UGX",
            stock_quantity=2, status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=buyer, status=Order.Status.PENDING, currency="UGX",
            subtotal=Decimal("20000.00"), total=Decimal("20000.00"),
            payment_method="cash_on_delivery",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            unit_price=product.price, quantity=1,
        )
        reservation = StockReservation.objects.create(
            order_item=item, quantity=1, expires_at=None,
        )
        from shipping.models import (
            Shipment, ShipmentVerificationChallenge, ShipmentVerificationEvent,
        )
        from django.utils import timezone
        shipment = Shipment.objects.create(order=order)
        shipment.status = Shipment.Status.OUT_FOR_DELIVERY
        shipment.save(update_fields=["status", "updated_at"])
        request = RequestFactory().post("/admin/orders/order/")
        request.user = staff
        request.session = {}
        request._messages = FallbackStorage(request)
        model_admin = OrderAdmin(Order, admin.site)

        # The legacy admin action must not bypass the customer identity checkpoint.
        model_admin.confirm_cod_delivery(request, Order.objects.filter(pk=order.pk))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, Shipment.Status.OUT_FOR_DELIVERY)

        now = timezone.now()
        challenge = ShipmentVerificationChallenge.objects.create(
            shipment=shipment,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            code_hash="b" * 64,
            issued_by=staff,
            expires_at=now,
            consumed_at=now,
        )
        ShipmentVerificationEvent.objects.create(
            challenge=challenge, actor=staff,
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            result="verified", detail="Customer QR and shipment OTP both verified.",
        )
        model_admin.confirm_cod_delivery(request, Order.objects.filter(pk=order.pk))

        order.refresh_from_db()
        reservation.refresh_from_db()
        self.assertEqual(order.status, Order.Status.DELIVERED)
        self.assertEqual(reservation.state, StockReservation.State.CONSUMED)
        self.assertTrue(StockReservationEvent.objects.filter(
            reservation=reservation,
            event_type=StockReservationEvent.EventType.CONSUMED,
        ).exists())



class CustomerOrderCancellationTests(APITestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        self.user = User.objects.create_user(username="order-cancel-customer", email="order-cancel-customer@example.test")
        self.other = User.objects.create_user(username="other-order-cancel-customer", email="other-order-cancel-customer@example.test")
        self.category = Category.objects.create(name="Cancel Goods", slug="cancel-goods")
        self.product = Product.objects.create(
            name="Cancel phone", slug="cancel-phone", category=self.category,
            sku="CANCEL-PHONE-001", price=Decimal("80000.00"),
            currency="UGX", stock_quantity=4, status=Product.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

    def checkout(self, method="cash_on_delivery"):
        return self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 2}],
                "shipping_address": "Nabiganda",
                "shipping_country": "Uganda",
                "payment_method": method,
            },
            format="json",
        )

    def cancel(self, order_id):
        return self.client.post(reverse("orders-cancel", kwargs={"pk": order_id}), {}, format="json")

    def test_customer_can_cancel_pending_cod_order_and_restore_stock_once(self):
        from orders.models import StockReservation, StockReservationEvent
        from shipping.models import Shipment, ShipmentEvent
        checkout = self.checkout()
        order_id = checkout.data["id"]
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)

        response = self.cancel(order_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], Order.Status.CANCELLED)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)
        reservation = StockReservation.objects.get(order_item__order_id=order_id)
        self.assertEqual(reservation.state, StockReservation.State.RELEASED)
        self.assertTrue(StockReservationEvent.objects.filter(
            reservation=reservation,
            event_type=StockReservationEvent.EventType.RELEASED,
        ).exists())
        shipment = Shipment.objects.get(order_id=order_id)
        self.assertEqual(shipment.status, Shipment.Status.CANCELLED)
        self.assertTrue(ShipmentEvent.objects.filter(
            shipment=shipment, event_type=ShipmentEvent.EventType.CANCELLED
        ).exists())

        repeated = self.cancel(order_id)
        self.assertEqual(repeated.status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_customer_can_cancel_online_order_only_before_payment_attempt(self):
        checkout = self.checkout("card")
        response = self.cancel(checkout.data["id"])
        self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_customer_cannot_cancel_when_payment_outcome_is_uncertain(self):
        from payments.models import Payment
        checkout = self.checkout("mtn_momo")
        order = Order.objects.get(pk=checkout.data["id"])
        Payment.objects.create(
            order=order, user=self.user, provider="mtn_momo",
            amount=order.total, currency=order.currency,
            status=Payment.Status.CREATED,
        )
        response = self.cancel(order.pk)
        self.assertEqual(response.status_code, 409)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(self.product.stock_quantity, 2)

    def test_customer_cannot_cancel_another_customers_order(self):
        checkout = self.checkout()
        self.client.force_authenticate(self.other)
        response = self.cancel(checkout.data["id"])
        self.assertIn(response.status_code, (404, 403))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)

    def test_customer_cannot_cancel_after_shipment_pickup(self):
        from shipping.models import Shipment
        checkout = self.checkout()
        shipment = Shipment.objects.get(order_id=checkout.data["id"])
        shipment.status = Shipment.Status.PICKED_UP
        shipment.save(update_fields=["status", "updated_at"])
        response = self.cancel(checkout.data["id"])
        self.assertEqual(response.status_code, 409)
        order = Order.objects.get(pk=checkout.data["id"])
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(self.product.stock_quantity, 2)

    def test_customer_can_cancel_after_provider_confirms_payment_failure(self):
        from payments.models import Payment
        checkout = self.checkout("mtn_momo")
        order = Order.objects.get(pk=checkout.data["id"])
        Payment.objects.create(
            order=order, user=self.user, provider="mtn_momo",
            amount=order.total, currency=order.currency,
            status=Payment.Status.FAILED,
        )
        response = self.cancel(order.pk)
        self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_customer_cannot_cancel_a_succeeded_payment(self):
        from payments.models import Payment
        checkout = self.checkout("mtn_momo")
        order = Order.objects.get(pk=checkout.data["id"])
        Payment.objects.create(
            order=order, user=self.user, provider="mtn_momo",
            amount=order.total, currency=order.currency,
            status=Payment.Status.SUCCEEDED,
        )
        response = self.cancel(order.pk)
        self.assertEqual(response.status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)


class ReturnLinkedRefundRequestTests(APITestCase):
    def setUp(self):
        from decimal import Decimal
        from catalog.models import Category, Product
        from orders.models import OrderItem
        from shipping.models import ReturnRequest
        self.customer = User.objects.create_user(username="return-linked-refund-customer")
        self.category = Category.objects.create(name="Linked Refund", slug="linked-refund")
        self.product = Product.objects.create(
            name="Linked refund item", slug="linked-refund-item", category=self.category,
            sku="LINKED-REFUND-001", price=Decimal("100.00"), currency="UGX",
            stock_quantity=3, status=Product.Status.ACTIVE,
        )
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            currency="UGX", subtotal=Decimal("100.00"), total=Decimal("100.00"),
            payment_method="cash_on_delivery",
        )
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            unit_price=Decimal("100.00"), quantity=1,
        )
        self.return_request = ReturnRequest.objects.create(
            order=self.order, order_item=self.item, user=self.customer,
            reason="Item arrived damaged and unusable.",
            status=ReturnRequest.Status.RECEIVED,
        )
        self.client.force_authenticate(self.customer)

    def request_refund(self, item=None, return_request=None):
        payload = {
            "order_item": (item or self.item).pk,
            "requested_amount": "50.00",
            "reason": "The returned item was damaged.",
        }
        if return_request is not None:
            payload["return_request"] = return_request.pk
        return self.client.post(reverse("refund-requests-list"), payload, format="json")

    def test_refund_can_link_to_received_return_for_exact_item(self):
        response = self.request_refund(return_request=self.return_request)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["return_request"], self.return_request.pk)

    def test_refund_cannot_link_to_return_before_inspection(self):
        from shipping.models import ReturnRequest
        self.return_request.status = ReturnRequest.Status.APPROVED
        self.return_request.save(update_fields=["status"])
        response = self.request_refund(return_request=self.return_request)
        self.assertEqual(response.status_code, 400)
        self.assertIn("return_request", response.data)

    def test_refund_cannot_link_to_another_order_item_return(self):
        from decimal import Decimal
        from orders.models import OrderItem
        other_item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name="Different item",
            unit_price=Decimal("50.00"), quantity=1,
        )
        response = self.request_refund(item=other_item, return_request=self.return_request)
        self.assertEqual(response.status_code, 400)
        self.assertIn("return_request", response.data)

    def test_return_request_can_be_linked_to_only_one_refund(self):
        first = self.request_refund(return_request=self.return_request)
        second = self.request_refund(return_request=self.return_request)
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 400)

    def test_refund_without_return_link_remains_supported(self):
        response = self.request_refund()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["return_request"])


class CustomerOrderShipmentSummaryTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="shipment-summary-customer",
            email="shipment-summary-customer@example.com",
            password="Strong-test-password-123",
        )
        self.other_customer = User.objects.create_user(
            username="shipment-summary-other",
            email="shipment-summary-other@example.com",
            password="Strong-test-password-123",
        )
        self.order = Order.objects.create(
            user=self.customer,
            status=Order.Status.SHIPPED,
            shipping_address="Private delivery address",
            shipping_country="Uganda",
            currency="UGX",
            total="120000.00",
        )
        from shipping.models import Shipment, ShipmentEvent
        self.shipment = Shipment.objects.create(
            order=self.order,
            status=Shipment.Status.IN_TRANSIT,
            destination_address="Private destination",
            destination_latitude=0.5,
            destination_longitude=32.5,
        )
        ShipmentEvent.objects.create(
            shipment=self.shipment,
            event_type=ShipmentEvent.EventType.DEPARTURE,
            title="Package departed sorting centre",
            description="Internal courier note must not be exposed.",
            location="Private warehouse location",
        )

    def test_customer_order_detail_includes_safe_shipment_progress(self):
        self.client.force_authenticate(self.customer)
        response = self.client.get(reverse("orders-detail", args=[self.order.pk]))
        self.assertEqual(response.status_code, 200)
        summary = response.data["shipment_summary"]
        self.assertEqual(summary["tracking_number"], self.shipment.tracking_number)
        self.assertEqual(summary["status"], "in_transit")
        self.assertNotIn("last_event_title", summary)  # Free-text internal titles are not customer-safe.
        self.assertFalse(summary["delivery_confirmed"])
        self.assertNotIn("destination_address", summary)
        self.assertNotIn("destination_latitude", summary)
        self.assertNotIn("description", summary)
        self.assertEqual(len(summary["events"]), 1)
        self.assertEqual(summary["events"][0]["status_display"], "Departed")
        self.assertIn("timestamp", summary["events"][0])
        self.assertNotIn("description", summary["events"][0])
        self.assertNotIn("location", summary["events"][0])
        self.assertNotIn("latitude", summary["events"][0])

    def test_customer_cannot_view_another_customers_order_shipment(self):
        self.client.force_authenticate(self.other_customer)
        response = self.client.get(reverse("orders-detail", args=[self.order.pk]))
        self.assertEqual(response.status_code, 404)


class ManualDeliveryAssessmentFixtureMixin:
    def setUp(self):
        super().setUp()
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        from datetime import timedelta
        from decimal import Decimal
        from catalog.models import Category, Product
        from sellers.models import SellerProfile
        from shipping.models import CustomerDeliveryLocation, DeliveryTariff, ManualDeliveryAssessment
        self.customer = get_user_model().objects.create_user(username="manual-checkout-buyer", email="manual-checkout-buyer@example.test")
        self.client.force_authenticate(self.customer)
        seller_user = get_user_model().objects.create_user(username="manual-checkout-seller", email="manual-checkout-seller@example.test")
        self.seller = SellerProfile.objects.create(
            user=seller_user, store_name="Manual Checkout Seller",
            store_slug="manual-checkout-seller", status=SellerProfile.Status.VERIFIED,
        )
        category = Category.objects.create(name="Manual delivery goods", slug="manual-delivery-goods")
        self.product = Product.objects.create(
            name="Manual delivery item", slug="manual-delivery-item",
            category=category, sku="MANUAL-DELIVERY-001", price=Decimal("10000.00"),
            currency="UGX", stock_quantity=4, status=Product.Status.ACTIVE, seller=self.seller,
        )
        self.location = CustomerDeliveryLocation.objects.create(
            user=self.customer, label="Manual address",
            address="Village centre, Nabiganda", latitude=None, longitude=None,
        )
        self.tariff = DeliveryTariff.objects.create(
            name="Manual address tariff", currency="UGX",
            base_fee=Decimal("0.00"), rate_per_km=Decimal("0.00"),
            minimum_fee=Decimal("0.00"), manual_address_fee=Decimal("2500.00"),
            max_service_distance_km=Decimal("50.000"), active=True,
        )
        self.assessment = ManualDeliveryAssessment.objects.create(
            customer=self.customer, seller=self.seller, delivery_location=self.location,
            address_snapshot=self.location.address,
            status=ManualDeliveryAssessment.Status.APPROVED,
            tariff=self.tariff, currency_snapshot="UGX",
            fee_snapshot=Decimal("2500.00"),
            reviewed_by=get_user_model().objects.create_superuser(
                username="manual-checkout-reviewer", email="manual-reviewer@example.test",
                password="Strong-test-password-123",
            ),
            reviewed_at=timezone.now(), decision_note="Approved after manual logistics review.",
            expires_at=timezone.now() + timedelta(minutes=20),
        )
        self.assessment.accepted_at = timezone.now()
        self.assessment.save(update_fields=["accepted_at"])

    def checkout(self):
        return self.client.post(
            reverse("orders-checkout"),
            {
                "items": [{"product_id": self.product.pk, "quantity": 1}],
                "shipping_address": self.location.address,
                "shipping_country": "Uganda",
                "manual_delivery_assessment_ids": [self.assessment.pk],
            }, format="json",
        )

class ManualDeliveryAssessmentCheckoutTests(ManualDeliveryAssessmentFixtureMixin, APITestCase):
    def test_accepted_manual_assessment_is_included_in_order_total_without_fabricated_distance(self):
        from shipping.models import OrderDeliveryLeg
        response = self.checkout()
        self.assertEqual(response.status_code, 201, response.data)
        order = Order.objects.get(pk=response.data["id"])
        leg = OrderDeliveryLeg.objects.get(order=order)
        self.assertEqual(order.shipping_fee, Decimal("2500.00"))
        self.assertEqual(order.total, Decimal("12500.00"))
        self.assertEqual(leg.manual_assessment, self.assessment)
        self.assertIsNone(leg.quote_id)
        self.assertIsNone(leg.distance_km)
        self.assertEqual(leg.fee, Decimal("2500.00"))
        self.assertEqual(response.data["delivery_legs"][0]["delivery_method"], "manual_address_assessment")

    def test_manual_assessment_cannot_be_reused_for_another_order(self):
        first = self.checkout()
        self.assertEqual(first.status_code, 201, first.data)
        second = self.checkout()
        self.assertEqual(second.status_code, 400, second.data)
        self.assertEqual(Order.objects.count(), 1)

    def test_unaccepted_manual_assessment_cannot_be_used_at_checkout(self):
        self.assessment.accepted_at = None
        self.assessment.save(update_fields=["accepted_at"])
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_supports_mixed_gps_and_manual_delivery_across_sellers(self):
        from datetime import timedelta
        from decimal import Decimal
        from django.utils import timezone
        from catalog.models import Product
        from sellers.models import SellerProfile
        from shipping.models import CustomerDeliveryLocation, DeliveryQuote, OrderDeliveryLeg

        seller_user = type(self.customer).objects.create_user(username="gps-mixed-checkout-seller", email="gps-mixed-checkout-seller@example.test")
        verifier = type(self.customer).objects.create_user(
            username="gps-mixed-location-verifier", email="gps-mixed-location-verifier@example.test",
        )
        gps_seller = SellerProfile.objects.create(
            user=seller_user, store_name="GPS Mixed Seller",
            store_slug="gps-mixed-seller", status=SellerProfile.Status.VERIFIED,
            store_address="Verified GPS Mixed Seller pickup point",
            store_latitude=Decimal("0.500000"), store_longitude=Decimal("32.500000"),
            store_location_verified=True,
            store_location_verified_at=timezone.now(),
            store_location_verified_by=verifier,
        )
        gps_product = Product.objects.create(
            name="GPS delivery item", slug="gps-delivery-item",
            category=self.product.category, sku="GPS-MIXED-001",
            price=Decimal("10000.00"), currency="UGX", stock_quantity=3,
            status=Product.Status.ACTIVE, seller=gps_seller,
        )
        gps_location = CustomerDeliveryLocation.objects.create(
            user=self.customer, label="GPS destination", address=self.location.address,
            latitude=Decimal("0.600000"), longitude=Decimal("32.600000"),
            gps_consent=True,
        )
        quote = DeliveryQuote.objects.create(
            customer=self.customer, seller=gps_seller, delivery_location=gps_location,
            tariff=self.tariff,
            origin_latitude=gps_seller.store_latitude,
            origin_longitude=gps_seller.store_longitude,
            destination_latitude=gps_location.latitude,
            destination_longitude=gps_location.longitude,
            distance_km=Decimal("12.500"), duration_seconds=1800,
            currency="UGX", base_fee_snapshot=Decimal("0.00"),
            rate_per_km_snapshot=Decimal("0.00"),
            minimum_fee_snapshot=Decimal("0.00"), fee=Decimal("1500.00"),
            routing_provider="test-router",
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        response = self.client.post(
            reverse("orders-checkout"),
            {
                "items": [
                    {"product_id": self.product.pk, "quantity": 1},
                    {"product_id": gps_product.pk, "quantity": 1},
                ],
                "shipping_address": self.location.address,
                "shipping_country": "Uganda",
                "manual_delivery_assessment_ids": [self.assessment.pk],
                "delivery_quote_references": [str(quote.reference)],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.shipping_fee, Decimal("4000.00"))
        self.assertEqual(order.total, Decimal("24000.00"))
        legs = list(OrderDeliveryLeg.objects.filter(order=order).order_by("seller_id"))
        self.assertEqual(len(legs), 2)
        self.assertEqual({leg.delivery_method if hasattr(leg, "delivery_method") else ("gps" if leg.quote_id else "manual") for leg in legs}, {"gps", "manual"})
        self.assertEqual(sum((leg.fee for leg in legs), Decimal("0.00")), order.shipping_fee)


class ManualDeliveryAssessmentCustomerLifecycleTests(ManualDeliveryAssessmentFixtureMixin, APITestCase):
    def test_customer_can_list_only_own_assessments_with_status_and_events(self):
        from django.urls import reverse
        from shipping.models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        other = type(self.customer).objects.create_user(username="other-manual-customer")
        foreign = ManualDeliveryAssessment.objects.create(
            customer=other, seller=self.seller, delivery_location=self.location,
            address_snapshot="Other private address",
        )
        ManualDeliveryAssessmentEvent.objects.create(
            assessment=self.assessment, actor=self.customer,
            action="requested", detail="Request submitted by customer.",
        )
        response = self.client.get(reverse("manual-delivery-assessment-create"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["assessment_id"] for row in response.data], [self.assessment.pk])
        self.assertNotIn(foreign.pk, [row["assessment_id"] for row in response.data])
        self.assertEqual(response.data[0]["events"][0]["action"], "requested")

    def test_customer_can_cancel_pending_assessment_and_event_is_recorded(self):
        from django.urls import reverse
        from shipping.models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        pending = ManualDeliveryAssessment.objects.create(
            customer=self.customer, seller=self.seller,
            delivery_location=self.location, address_snapshot=self.location.address,
        )
        response = self.client.post(
            reverse("manual-delivery-assessment-cancel", kwargs={"assessment_id": pending.pk}),
            {}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        pending.refresh_from_db()
        self.assertEqual(pending.status, ManualDeliveryAssessment.Status.CANCELLED)
        self.assertEqual(
            ManualDeliveryAssessmentEvent.objects.filter(assessment=pending, action="cancelled").count(), 1
        )

    def test_customer_cannot_cancel_an_assessment_after_accepting_it(self):
        from django.urls import reverse
        response = self.client.post(
            reverse("manual-delivery-assessment-cancel", kwargs={"assessment_id": self.assessment.pk}),
            {}, format="json",
        )
        self.assertEqual(response.status_code, 409)


class ManualDeliveryAssessmentRequestApiTests(ManualDeliveryAssessmentFixtureMixin, APITestCase):
    def test_customer_can_request_manual_assessment_for_own_saved_address(self):
        from django.urls import reverse
        from shipping.models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        response = self.client.post(
            reverse("manual-delivery-assessment-create"),
            {"seller_id": self.seller.pk, "delivery_location_id": self.location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        assessment = ManualDeliveryAssessment.objects.get(pk=response.data["assessment_id"])
        self.assertEqual(assessment.customer, self.customer)
        self.assertEqual(assessment.seller, self.seller)
        self.assertEqual(assessment.address_snapshot, self.location.address)
        self.assertEqual(assessment.status, ManualDeliveryAssessment.Status.PENDING)
        self.assertIsNone(assessment.fee_snapshot)
        self.assertEqual(
            ManualDeliveryAssessmentEvent.objects.filter(assessment=assessment, action="requested").count(), 1
        )

    def test_manual_assessment_request_rejects_location_with_gps_coordinates(self):
        from django.urls import reverse
        from shipping.models import CustomerDeliveryLocation, ManualDeliveryAssessment
        gps_location = CustomerDeliveryLocation.objects.create(
            user=self.customer, label="GPS address", address="GPS address",
            latitude="0.500000", longitude="32.500000", gps_consent=True,
        )
        response = self.client.post(
            reverse("manual-delivery-assessment-create"),
            {"seller_id": self.seller.pk, "delivery_location_id": gps_location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ManualDeliveryAssessment.objects.count(), 1)  # only the inherited fixture

    def test_manual_assessment_request_cannot_use_another_customers_location(self):
        from django.urls import reverse
        from shipping.models import CustomerDeliveryLocation, ManualDeliveryAssessment
        other = type(self.customer).objects.create_user(username="foreign-address-owner")
        foreign_location = CustomerDeliveryLocation.objects.create(
            user=other, label="Private", address="Private address",
        )
        response = self.client.post(
            reverse("manual-delivery-assessment-create"),
            {"seller_id": self.seller.pk, "delivery_location_id": foreign_location.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(ManualDeliveryAssessment.objects.count(), 1)  # only the inherited fixture



class ManualDeliveryAssessmentLogisticsQueueTests(ManualDeliveryAssessmentFixtureMixin, APITestCase):
    def test_logistics_supervisor_can_view_pending_queue_only(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        from django.urls import reverse
        from shipping.models import ManualDeliveryAssessment
        supervisor = get_user_model().objects.create_user(
            username="manual-queue-supervisor", is_staff=True
        )
        supervisor.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:supervisor"))
        pending = ManualDeliveryAssessment.objects.create(
            customer=self.customer, seller=self.seller,
            delivery_location=self.location, address_snapshot=self.location.address,
        )
        self.client.force_authenticate(supervisor)
        response = self.client.get(reverse("manual-delivery-assessment-review-queue"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["assessment_id"] for row in response.data], [pending.pk])
        self.assertNotIn("customer_reference", response.data[0])
        self.assertEqual(response.data[0]["address"], self.location.address)

    def test_logistics_supervisor_approval_uses_configured_manual_fee_and_audit_event(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        from django.urls import reverse
        from shipping.models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        supervisor = get_user_model().objects.create_user(
            username="manual-approve-supervisor", is_staff=True
        )
        supervisor.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:supervisor"))
        pending = ManualDeliveryAssessment.objects.create(
            customer=self.customer, seller=self.seller,
            delivery_location=self.location, address_snapshot=self.location.address,
        )
        self.client.force_authenticate(supervisor)
        response = self.client.post(
            reverse("manual-delivery-assessment-review", kwargs={"assessment_id": pending.pk}),
            {"decision": "approve", "note": "Address reviewed and fee confirmed."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        pending.refresh_from_db()
        self.assertEqual(pending.status, ManualDeliveryAssessment.Status.APPROVED)
        self.assertEqual(str(pending.fee_snapshot), "2500.00")
        self.assertEqual(pending.tariff, self.tariff)
        self.assertTrue(ManualDeliveryAssessmentEvent.objects.filter(
            assessment=pending, actor=supervisor, action="approved"
        ).exists())

    def test_logistics_viewer_cannot_access_assessment_queue(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        viewer = get_user_model().objects.create_user(
            username="manual-queue-viewer", is_staff=True
        )
        viewer.groups.add(Group.objects.create(name="ETG:DIVISION:logistics:viewer"))
        self.client.force_authenticate(viewer)
        response = self.client.get("/api/shipping/manual-delivery-assessments/review-queue/")
        self.assertEqual(response.status_code, 403)
