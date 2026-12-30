from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from orders.models import Order
from .models import Payment, PaymentEvent


User = get_user_model()


class PaymentSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="payment-buyer",
            email="payment-buyer@example.test",
            password="Strong-test-password-123",
        )
        self.client.force_authenticate(self.user)
        from group_finance.models import LedgerAccount, MarketplaceCommissionPostingMap
        clearing = LedgerAccount.objects.create(code="PAY-MKT-CLEAR", name="Marketplace clearing", account_type="asset", normal_balance="debit")
        revenue = LedgerAccount.objects.create(code="PAY-MKT-REV", name="Marketplace commission revenue", account_type="income", normal_balance="credit")
        payable = LedgerAccount.objects.create(code="PAY-MKT-PAY", name="Seller payable", account_type="liability", normal_balance="credit")
        MarketplaceCommissionPostingMap.objects.create(
            clearing_asset_account=clearing, commission_income_account=revenue,
            seller_payable_account=payable,
        )
        self.order = Order.objects.create(
            user=self.user,
            currency="UGX",
            subtotal=Decimal("50000.00"),
            total=Decimal("50000.00"),
            shipping_address="Nabiganda",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )

    @patch("payments.views.get_payment_provider")
    def test_repeated_initialization_does_not_create_second_provider_charge(self, get_provider):
        provider = Mock()
        provider.collect.return_value = {
            "reference": "mtn-transaction-1",
            "provider_response": {"status": "PENDING"},
        }
        get_provider.return_value = provider

        first = self.client.post(
            "/api/payments/initialize/",
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "256700000000"},
            format="json",
        )
        second = self.client.post(
            "/api/payments/initialize/",
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "256700000000"},
            format="json",
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(provider.collect.call_count, 1)
        self.assertEqual(Payment.objects.count(), 1)
        saved_metadata = Payment.objects.get(order=self.order).metadata
        self.assertNotIn("provider_response", saved_metadata)
        self.assertNotIn("http_status", saved_metadata)
        self.assertTrue(saved_metadata.get("external_id"))

    @patch("payments.views.get_payment_provider")
    def test_verified_provider_amount_currency_and_external_id_mark_order_paid(self, get_provider):
        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="mtn-transaction-1",
            amount=Decimal("50000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-1-ABC123"},
        )
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCESSFUL",
            "provider_response": {
                "status": "SUCCESSFUL",
                "amount": "50000",
                "currency": "UGX",
                "externalId": "ENOCK-1-ABC123",
            },
        }
        get_provider.return_value = provider

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")

        self.assertEqual(response.status_code, 200)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(self.order.status, Order.Status.PAID)

    @patch("payments.views.get_payment_provider")
    def test_mismatched_provider_amount_does_not_mark_order_paid(self, get_provider):
        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="mtn-transaction-2",
            amount=Decimal("50000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-1-ABC123"},
        )
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCESSFUL",
            "provider_response": {
                "status": "SUCCESSFUL",
                "amount": "1",
                "currency": "UGX",
                "externalId": "ENOCK-1-ABC123",
            },
        }
        get_provider.return_value = provider

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")

        self.assertEqual(response.status_code, 409)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, Order.Status.PENDING)
        self.assertTrue(PaymentEvent.objects.filter(
            payment=payment, event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH
        ).exists())

    def test_webhook_without_provider_authentication_fails_closed(self):
        response = self.client.post(
            "/api/payments/webhooks/mtn_momo/",
            {"status": "SUCCESSFUL"},
            format="json",
        )
        self.assertEqual(response.status_code, 503)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_payment_api_does_not_allow_client_mutation(self):
        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            amount=Decimal("50000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
        )
        response = self.client.patch(
            f"/api/payments/{payment.pk}/",
            {"status": Payment.Status.SUCCEEDED, "amount": "1.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 405)


    @patch("payments.views.get_payment_provider")
    def test_verified_success_does_not_pay_cancelled_order(self, get_provider):
        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="mtn-cancelled-order",
            amount=Decimal("50000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-CANCELLED-ORDER"},
        )
        self.order.status = Order.Status.CANCELLED
        self.order.save(update_fields=["status", "updated_at"])
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCESSFUL",
            "provider_response": {
                "status": "SUCCESSFUL",
                "amount": "50000",
                "currency": "UGX",
                "externalId": "ENOCK-CANCELLED-ORDER",
            },
        }
        get_provider.return_value = provider

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")

        self.assertEqual(response.status_code, 409)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertTrue(PaymentEvent.objects.filter(
            payment=payment,
            event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
            safe_metadata__verification_result="order_not_payable",
        ).exists())

    @patch("payments.views.get_payment_provider")
    def test_verified_payment_creates_commission_snapshot_for_approved_seller(self, get_provider):
        from catalog.models import Category, Product
        from commissions.models import CommissionEntry
        from orders.models import OrderItem
        from sellers.models import SellerProfile

        seller_user = User.objects.create_user(username="payment-ledger-seller", email="payment-ledger-seller@example.test")
        seller = SellerProfile.objects.create(
            user=seller_user,
            store_name="Payment Ledger Store",
            store_slug="payment-ledger-store",
            status=SellerProfile.Status.VERIFIED,
            commission_rate=Decimal("5.00"),
            commission_agreement_approved=True,
            commission_agreement_reference="SIGNED-AGREEMENT-2026-001",
        )
        category = Category.objects.create(name="Payment Ledger Category", slug="payment-ledger-category")
        product = Product.objects.create(
            name="Payment Ledger Product", slug="payment-ledger-product",
            category=category, seller=seller, sku="PAYMENT-LEDGER-001",
            price=Decimal("50000.00"), currency="UGX", stock_quantity=2,
            status=Product.Status.ACTIVE,
        )
        OrderItem.objects.create(
            order=self.order, product=product, product_name=product.name,
            seller_name=seller.store_name, unit_price=Decimal("50000.00"), quantity=1,
        )
        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="mtn-ledger-payment",
            amount=Decimal("50000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-1-LEDGER"},
        )
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCESSFUL",
            "provider_response": {
                "status": "SUCCESSFUL",
                "amount": "50000",
                "currency": "UGX",
                "externalId": "ENOCK-1-LEDGER",
            },
        }
        get_provider.return_value = provider

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(CommissionEntry.objects.count(), 1)
        entry = CommissionEntry.objects.get()
        self.assertEqual(entry.gross_amount, Decimal("50000.00"))
        self.assertEqual(entry.commission_amount, Decimal("2500.00"))
        from notifications.models import Notification
        seller_notice = Notification.objects.get(user=seller_user, related_id=self.order.pk)
        self.assertEqual(seller_notice.notification_type, "order")
        self.assertEqual(seller_notice.related_type, "order")
        self.assertIn("Payment for order", seller_notice.message)
        self.assertIn("verified", seller_notice.message)
        self.assertNotIn(self.order.shipping_address, seller_notice.message)

    @patch("payments.views.get_payment_provider")
    def test_uncertain_provider_failure_blocks_duplicate_collection_retry(self, get_provider):
        from payments.providers import ProviderError

        provider = Mock()
        provider.collect.side_effect = ProviderError("network timeout after request")
        get_provider.return_value = provider
        payload = {
            "order_id": self.order.pk,
            "provider": "mtn_momo",
            "phone": "256700000000",
        }

        first = self.client.post("/api/payments/initialize/", payload, format="json")
        second = self.client.post("/api/payments/initialize/", payload, format="json")

        self.assertEqual(first.status_code, 503)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(provider.collect.call_count, 1)
        payment = Payment.objects.get(order=self.order)
        self.assertEqual(payment.status, Payment.Status.CREATED)
        self.assertTrue(PaymentEvent.objects.filter(
            payment=payment,
            event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
            safe_metadata__verification_result="initialization_uncertain",
        ).exists())

    @patch("payments.views.get_payment_provider")
    def test_provider_error_does_not_leak_raw_processor_details(self, get_provider):
        from payments.providers import ProviderError

        provider = Mock()
        provider.collect.side_effect = ProviderError("private token=processor-secret")
        get_provider.return_value = provider
        response = self.client.post(
            "/api/payments/initialize/",
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "256700000000"},
            format="json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("processor-secret", str(response.data))
        self.assertIn("Automatic retry is blocked", response.data["detail"])
        import uuid
        payment = Payment.objects.get(order=self.order)
        self.assertEqual(uuid.UUID(payment.reference).version, 4)
        self.assertEqual(provider.collect.call_args.kwargs["reference"], payment.reference)
        self.assertEqual(
            provider.collect.call_args.kwargs["external_id"],
            payment.metadata["external_id"],
        )


    @patch("payments.views.get_payment_provider")
    def test_confirmed_failed_payment_can_start_a_new_audited_attempt(self, get_provider):
        import uuid

        self.payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="old-provider-transaction",
            amount=self.order.total,
            currency=self.order.currency,
            status=Payment.Status.FAILED,
            metadata={
                "external_id": "OLD-ETG-REFERENCE",
                "verified_provider_status": {"status": "FAILED"},
            },
        )
        self.payment.status = Payment.Status.FAILED
        self.payment.reference = "old-provider-transaction"
        self.payment.metadata = {
            "external_id": "OLD-ETG-REFERENCE",
            "verified_provider_status": {"status": "FAILED"},
        }
        self.payment.save(update_fields=["status", "reference", "metadata", "updated_at"])
        provider = Mock()
        provider.configured.return_value = True
        provider.supports_currency.return_value = True
        provider.collect.return_value = {
            "reference": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        }
        get_provider.return_value = provider
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/api/payments/initialize/",
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "256772123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertEqual(uuid.UUID(provider.collect.call_args.kwargs["reference"]).version, 4)
        self.assertNotEqual(self.payment.reference, "old-provider-transaction")
        self.assertNotEqual(self.payment.metadata["external_id"], "OLD-ETG-REFERENCE")
        retry_event = PaymentEvent.objects.get(
            payment=self.payment,
            previous_status=Payment.Status.FAILED,
            current_status=Payment.Status.CREATED,
        )
        self.assertEqual(retry_event.provider_reference, "old-provider-transaction")
        self.assertEqual(retry_event.safe_metadata["verification_result"], "retry_after_verified_failure")

    @patch("payments.views.get_payment_provider")
    def test_currency_mismatch_is_rejected_before_provider_submission(self, get_provider):
        order = Order.objects.create(
            user=self.owner, currency="UGX",
            subtotal=Decimal("9000.00"), total=Decimal("9000.00"),
            shipping_address="Butaleja", shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        provider = Mock()
        provider.configured.return_value = True
        provider.supports_currency.return_value = False
        get_provider.return_value = provider
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            "/api/payments/initialize/",
            {"order_id": order.pk, "provider": "mtn_momo", "phone": "256772123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["integration_status"], "currency_not_supported")
        provider.collect.assert_not_called()
        payment = Payment.objects.get(order=order)
        self.assertEqual(payment.status, Payment.Status.CREATED)
        self.assertFalse(payment.reference)

    def test_customer_cannot_enumerate_or_retrieve_another_customers_payment(self):
        other_user = User.objects.create_user(
            username="private-payment-owner",
            email="private-payment-owner@example.test",
            password="Strong-test-password-123",
        )
        other_order = Order.objects.create(
            user=other_user,
            currency="UGX",
            subtotal=Decimal("12000.00"),
            total=Decimal("12000.00"),
            shipping_address="Private payment address",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        private_payment = Payment.objects.create(
            order=other_order,
            user=other_user,
            provider="mtn_momo",
            reference="PRIVATE-PAYMENT-REF",
            amount=Decimal("12000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"secret": "must-not-be-disclosed"},
        )

        listing = self.client.get("/api/payments/")
        detail = self.client.get(f"/api/payments/{private_payment.pk}/")

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(detail.status_code, 404)
        self.assertNotIn(
            private_payment.pk,
            [row["id"] for row in listing.data.get("results", listing.data)],
        )


    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": "whsec_test", "STRIPE_SECRET_KEY": "sk_test_placeholder"}, clear=False)
    @patch("stripe.Webhook.construct_event")
    def test_signed_stripe_success_confirms_matching_order(self, construct_event):
        self.order.payment_method = "card"
        self.order.save(update_fields=["payment_method", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.user, provider="card",
            reference="pi_signed_success", amount=Decimal("50000.00"),
            currency="UGX", status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-STRIPE-ORDER-1"},
        )
        construct_event.return_value = {
            "id": "evt_signed_success", "livemode": False,
            "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_signed_success", "status": "succeeded",
                "amount": 5000000, "currency": "ugx",
                "metadata": {"enock_reference": "ENOCK-STRIPE-ORDER-1"},
            }},
        }
        response = self.client.post(
            "/api/payments/webhooks/stripe/",
            data=b'{"id":"evt_signed_success"}',
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="t=123,v1=valid",
        )
        self.assertEqual(response.status_code, 200)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(self.order.status, Order.Status.PAID)
        construct_event.assert_called_once()

    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": "whsec_test", "STRIPE_SECRET_KEY": "sk_test_placeholder"}, clear=False)
    @patch("stripe.Webhook.construct_event")
    def test_signed_stripe_webhook_recovers_uncertain_intent_creation(self, construct_event):
        self.order.payment_method = "card"
        self.order.save(update_fields=["payment_method", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.user, provider="card",
            reference="ENOCK-WEBHOOK-RECOVERY-1", amount=Decimal("50000.00"),
            currency="UGX", status=Payment.Status.CREATED,
            metadata={"external_id": "ENOCK-WEBHOOK-RECOVERY-1"},
        )
        construct_event.return_value = {
            "id": "evt_recovered_intent", "livemode": False,
            "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_webhook_recovered", "status": "succeeded",
                "amount": 5000000, "currency": "ugx",
                "metadata": {"enock_reference": "ENOCK-WEBHOOK-RECOVERY-1"},
            }},
        }
        response = self.client.post(
            "/api/payments/webhooks/stripe/", data=b"{}",
            content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=valid",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["processed"])
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(payment.reference, "pi_webhook_recovered")
        self.assertEqual(self.order.status, Order.Status.PAID)
        self.assertTrue(PaymentEvent.objects.filter(
            payment=payment,
            safe_metadata__verification_result="provider_reference_recovered",
        ).exists())

    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": "whsec_test", "STRIPE_SECRET_KEY": "sk_test_placeholder"}, clear=False)
    @patch("stripe.Webhook.construct_event")
    def test_stripe_webhook_rejects_amount_mismatch_without_paying_order(self, construct_event):
        self.order.payment_method = "card"
        self.order.save(update_fields=["payment_method", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.user, provider="card",
            reference="pi_bad_amount", amount=Decimal("50000.00"),
            currency="UGX", status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-STRIPE-ORDER-2"},
        )
        construct_event.return_value = {
            "id": "evt_bad_amount", "livemode": False, "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_bad_amount", "status": "succeeded",
                "amount": 100, "currency": "ugx",
                "metadata": {"enock_reference": "ENOCK-STRIPE-ORDER-2"},
            }},
        }
        response = self.client.post(
            "/api/payments/webhooks/card/", data=b"{}",
            content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=valid",
        )
        self.assertEqual(response.status_code, 200)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, Order.Status.PENDING)
        self.assertTrue(PaymentEvent.objects.filter(
            payment=payment,
            event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
        ).exists())

    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": "whsec_test", "STRIPE_SECRET_KEY": "sk_test_placeholder"}, clear=False)
    @patch("stripe.Webhook.construct_event")
    def test_duplicate_stripe_success_webhook_is_idempotent(self, construct_event):
        self.order.payment_method = "card"
        self.order.save(update_fields=["payment_method", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.user, provider="card",
            reference="pi_duplicate", amount=Decimal("50000.00"),
            currency="UGX", status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-STRIPE-ORDER-3"},
        )
        construct_event.return_value = {
            "id": "evt_duplicate", "livemode": False, "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_duplicate", "status": "succeeded",
                "amount": 5000000, "currency": "ugx",
                "metadata": {"enock_reference": "ENOCK-STRIPE-ORDER-3"},
            }},
        }
        url = "/api/payments/webhooks/stripe/"
        first = self.client.post(url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=valid")
        second = self.client.post(url, data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=valid")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.data["duplicate"])
        self.assertEqual(PaymentEvent.objects.filter(
            payment=payment, event_type=PaymentEvent.EventType.SUCCEEDED,
        ).count(), 1)

    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": "whsec_test", "STRIPE_SECRET_KEY": "sk_test_placeholder"}, clear=False)
    @patch("stripe.Webhook.construct_event")
    def test_stripe_webhook_rejects_live_event_in_test_mode(self, construct_event):
        self.order.payment_method = "card"
        self.order.save(update_fields=["payment_method", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.user, provider="card",
            reference="pi_wrong_mode", amount=Decimal("50000.00"),
            currency="UGX", status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-STRIPE-ORDER-MODE"},
        )
        construct_event.return_value = {
            "id": "evt_wrong_mode", "livemode": True,
            "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_wrong_mode", "status": "succeeded",
                "amount": 5000000, "currency": "ugx",
                "metadata": {"enock_reference": "ENOCK-STRIPE-ORDER-MODE"},
            }},
        }
        response = self.client.post(
            "/api/payments/webhooks/stripe/", data=b"{}",
            content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=valid",
        )
        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)

    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": "whsec_test", "STRIPE_SECRET_KEY": "sk_test_placeholder"}, clear=False)
    @patch("stripe.Webhook.construct_event", side_effect=ValueError("signature mismatch"))
    def test_stripe_webhook_rejects_invalid_signature_without_changing_payment(self, construct_event):
        self.order.payment_method = "card"
        self.order.save(update_fields=["payment_method", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.user, provider="card",
            reference="pi_invalid_signature", amount=Decimal("50000.00"),
            currency="UGX", status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-STRIPE-ORDER-4"},
        )
        response = self.client.post(
            "/api/payments/webhooks/stripe/", data=b"{}",
            content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=invalid",
        )
        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, Order.Status.PENDING)
        construct_event.assert_called_once()


    @patch.dict("os.environ", {"STRIPE_WEBHOOK_SECRET": ""}, clear=False)
    def test_stripe_webhook_fails_closed_without_webhook_secret(self):
        response = self.client.post(
            "/api/payments/webhooks/stripe/", data=b"{}",
            content_type="application/json", HTTP_STRIPE_SIGNATURE="t=123,v1=valid",
        )
        self.assertEqual(response.status_code, 503)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)



class MTNProviderIdempotencyTests(TestCase):
    @patch("payments.providers._json_request")
    def test_same_payment_reference_reuses_same_mtn_transaction_id(self, json_request):
        from payments.providers import MTNMoMoProvider

        provider = MTNMoMoProvider()
        provider.subscription_key = "test-subscription"
        provider.api_user = "test-user"
        provider.api_key = "test-key"
        provider.currency = "EUR"
        with patch.object(provider, "_token", return_value="test-token"):
            json_request.return_value = (202, {})
            first = provider.collect(
                amount=Decimal("1000.00"),
                currency="EUR",
                phone="256700000000",
                reference="f47ac10b-58cc-4372-a567-0e02b2c3d479",
                external_id="ENOCK-ORDER-123",
            )
            second = provider.collect(
                amount=Decimal("1000.00"),
                currency="EUR",
                phone="256700000000",
                reference="f47ac10b-58cc-4372-a567-0e02b2c3d479",
                external_id="ENOCK-ORDER-123",
            )

        import uuid
        self.assertEqual(first["reference"], second["reference"])
        self.assertEqual(uuid.UUID(first["reference"]).version, 4)
        self.assertEqual(
            json_request.call_args_list[0].kwargs["headers"]["X-Reference-Id"],
            json_request.call_args_list[1].kwargs["headers"]["X-Reference-Id"],
        )

    def test_mtn_collection_rejects_non_uuid_v4_reference_without_request(self):
        from payments.providers import MTNMoMoProvider, ProviderError

        provider = MTNMoMoProvider()
        provider.currency = "EUR"
        with patch.object(provider, "_token") as token:
            with self.assertRaisesRegex(ProviderError, "UUID v4"):
                provider.collect(
                    amount=Decimal("100.00"),
                    currency="EUR",
                    phone="256700000000",
                    reference="ETG-ORDER-NOT-UUID",
                    external_id="ETG-ORDER-123",
                )
            token.assert_not_called()

    def test_uganda_msisdn_accepts_local_and_international_formats(self):
        from payments.providers import _normalize_mtn_msisdn

        self.assertEqual(_normalize_mtn_msisdn("0772 123 456", production_uganda=True), "256772123456")
        self.assertEqual(_normalize_mtn_msisdn("+256 772-123-456", production_uganda=True), "256772123456")
        self.assertEqual(_normalize_mtn_msisdn("772123456", production_uganda=True), "256772123456")

    def test_uganda_msisdn_rejects_non_uganda_or_malformed_numbers(self):
        from payments.providers import ProviderError, _normalize_mtn_msisdn

        for value in ("077", "447700900123", "256ABC123456"):
            with self.subTest(value=value), self.assertRaises(ProviderError):
                _normalize_mtn_msisdn(value, production_uganda=True)


    @patch("payments.providers._json_request")
    @patch.dict("os.environ", {
        "MTN_MOMO_BASE_URL": "https://momoapi.momo.africa",
        "MTN_MOMO_SUBSCRIPTION_KEY": "prod-subscription",
        "MTN_MOMO_USER_ID": "uganda-user",
        "MTN_MOMO_CREDENTIAL_TOKEN": "uganda-token",
        "MTN_MOMO_TARGET_ENVIRONMENT": "mtnuganda",
        "MTN_MOMO_CURRENCY": "UGX",
        "ETG_LIVE_MONEY_ENABLED": "true",
    }, clear=False)
    def test_uganda_production_collection_uses_current_host_currency_and_normalized_phone(self, json_request):
        from payments.providers import MTNMoMoProvider

        json_request.side_effect = [
            (200, {"access_token": "access-token"}),
            (202, {}),
        ]
        result = MTNMoMoProvider().collect(
            amount=Decimal("15000.00"),
            currency="UGX",
            phone="0772 123 456",
            reference="f47ac10b-58cc-4372-a567-0e02b2c3d479",
            external_id="ENOCK-UGANDA-COLLECTION-001",
        )

        self.assertEqual(result["http_status"], 202)
        self.assertEqual(json_request.call_args_list[0].args[1], "https://momoapi.momo.africa/collection/token/")
        collect_call = json_request.call_args_list[1]
        self.assertEqual(
            collect_call.args[1],
            "https://momoapi.momo.africa/collection/v1_0/requesttopay",
        )
        self.assertEqual(collect_call.kwargs["headers"]["X-Target-Environment"], "mtnuganda")
        self.assertEqual(collect_call.kwargs["payload"]["currency"], "UGX")
        self.assertEqual(collect_call.kwargs["payload"]["payer"]["partyId"], "256772123456")
        self.assertEqual(collect_call.kwargs["payload"]["amount"], "15000.00")



    @patch.dict("os.environ", {
        "MTN_MOMO_BASE_URL": "https://momoapi.momo.africa",
        "MTN_MOMO_SUBSCRIPTION_KEY": "new-subscription",
        "MTN_MOMO_USER_ID": "new-user-id",
        "MTN_MOMO_CREDENTIAL_TOKEN": "new-credential-token",
        "MTN_MOMO_TARGET_ENVIRONMENT": "mtnuganda",
        "MTN_MOMO_CURRENCY": "UGX",
        "ETG_LIVE_MONEY_ENABLED": "true",
        "MTN_MOMO_API_USER": "",
        "MTN_MOMO_API_KEY": "",
    }, clear=False)
    def test_current_uganda_production_configuration_uses_new_momo_credentials(self):
        from payments.providers import MTNMoMoProvider

        provider = MTNMoMoProvider()
        self.assertTrue(provider.configured())
        self.assertEqual(provider._authorization_credentials(), ("new-user-id", "new-credential-token"))
        self.assertEqual(provider.base_url, "https://momoapi.momo.africa")
        self.assertEqual(provider.target_environment, "mtnuganda")
        self.assertEqual(provider.currency, "UGX")

    @patch.dict("os.environ", {
        "MTN_MOMO_BASE_URL": "https://proxy.momoapi.mtn.com",
        "MTN_MOMO_SUBSCRIPTION_KEY": "old-subscription",
        "MTN_MOMO_API_USER": "old-user",
        "MTN_MOMO_API_KEY": "old-key",
        "MTN_MOMO_TARGET_ENVIRONMENT": "mtnuganda",
        "ETG_LIVE_MONEY_ENABLED": "true",
    }, clear=False)
    def test_legacy_production_endpoint_is_not_accepted(self):
        from payments.providers import MTNMoMoProvider

        self.assertFalse(MTNMoMoProvider().configured())

    @patch.dict("os.environ", {
        "MTN_MOMO_BASE_URL": "https://sandbox.momodeveloper.mtn.com",
        "MTN_MOMO_SUBSCRIPTION_KEY": "sandbox-subscription",
        "MTN_MOMO_API_USER": "sandbox-user",
        "MTN_MOMO_API_KEY": "sandbox-key",
        "MTN_MOMO_TARGET_ENVIRONMENT": "sandbox",
        "MTN_MOMO_CURRENCY": "EUR",
        "ETG_LIVE_MONEY_ENABLED": "false",
    }, clear=False)
    def test_sandbox_configuration_requires_eur_and_legacy_sandbox_credentials(self):
        from payments.providers import MTNMoMoProvider

        provider = MTNMoMoProvider()
        self.assertTrue(provider.configured())
        self.assertEqual(provider._authorization_credentials(), ("sandbox-user", "sandbox-key"))

    @patch.dict("os.environ", {
        "MTN_MOMO_BASE_URL": "https://sandbox.momodeveloper.mtn.com",
        "MTN_MOMO_SUBSCRIPTION_KEY": "sandbox-subscription",
        "MTN_MOMO_API_USER": "sandbox-user",
        "MTN_MOMO_API_KEY": "sandbox-key",
        "MTN_MOMO_TARGET_ENVIRONMENT": "sandbox",
        "MTN_MOMO_CURRENCY": "EUR",
        "ETG_LIVE_MONEY_ENABLED": "false",
    }, clear=False)
    def test_sandbox_rejects_ugx_order_instead_of_sending_wrong_currency(self):
        from payments.providers import MTNMoMoProvider, ProviderError

        provider = MTNMoMoProvider()
        with self.assertRaises(ProviderError):
            provider.collect(
                amount=Decimal("1000.00"), currency="UGX",
                phone="256700000000", reference="ENOCK-ORDER-UGX",
            )



    @patch("payments.providers._json_request")
    @patch.dict("os.environ", {
        "MTN_MOMO_BASE_URL": "https://momoapi.momo.africa",
        "MTN_MOMO_SUBSCRIPTION_KEY": "new-subscription",
        "MTN_MOMO_USER_ID": "uganda-user",
        "MTN_MOMO_CREDENTIAL_TOKEN": "uganda-token",
        "MTN_MOMO_TARGET_ENVIRONMENT": "mtnuganda",
        "MTN_MOMO_CURRENCY": "UGX",
        "ETG_LIVE_MONEY_ENABLED": "true",
    }, clear=False)
    def test_one_api_token_uses_new_credentials_and_required_country_header(self, json_request):
        from payments.providers import MTNMoMoProvider
        import base64

        json_request.return_value = (200, {"access_token": "test-access-token"})
        provider = MTNMoMoProvider()
        self.assertEqual(provider._token(), "test-access-token")
        args, kwargs = json_request.call_args
        self.assertEqual(args[0], "POST")
        self.assertEqual(args[1], "https://momoapi.momo.africa/collection/token/")
        headers = kwargs["headers"]
        self.assertEqual(headers["X-Target-Environment"], "mtnuganda")
        self.assertEqual(headers["Ocp-Apim-Subscription-Key"], "new-subscription")
        self.assertEqual(
            headers["Authorization"],
            "Basic " + base64.b64encode(b"uganda-user:uganda-token").decode(),
        )


class PaymentEventImmutabilityTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username="payment-event-user", email="payment-event-user@example.test")
        order = Order.objects.create(
            user=user,
            currency="UGX",
            subtotal=Decimal("1000.00"),
            total=Decimal("1000.00"),
            shipping_address="Nabiganda",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        self.payment = Payment.objects.create(
            order=order, user=user, provider="mtn_momo",
            amount=Decimal("1000.00"), currency="UGX",
        )

    def test_event_cannot_be_updated_or_deleted(self):
        event = PaymentEvent.objects.create(
            payment=self.payment,
            event_type=PaymentEvent.EventType.INITIALIZED,
            current_status=Payment.Status.CREATED,
        )
        event.note = "altered"
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()

    def test_event_rejects_unapproved_metadata_keys(self):
        with self.assertRaises(ValueError):
            PaymentEvent.objects.create(
                payment=self.payment,
                event_type=PaymentEvent.EventType.INITIALIZED,
                safe_metadata={"access_token": "must-not-be-stored"},
            )


class PaymentSerializerRedactionTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username="payment-serializer-user", email="payment-serializer-user@example.test")
        order = Order.objects.create(
            user=user,
            currency="UGX",
            subtotal=Decimal("2500.00"),
            total=Decimal("2500.00"),
            shipping_address="Nabiganda",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        self.payment = Payment.objects.create(
            order=order, user=user, provider="mtn_momo",
            amount=Decimal("2500.00"), currency="UGX",
            metadata={
                "provider_response": {"payer": "private-data"},
                "external_id": "private-reference",
                "access_token": "must-never-be-returned",
                "verified_provider_status": {"raw": "sensitive"},
            },
        )

    def test_non_card_provider_metadata_is_not_exposed(self):
        from .serializers import PaymentSerializer

        data = PaymentSerializer(self.payment).data
        self.assertEqual(data["metadata"], {})
        self.assertNotIn("access_token", str(data))
        self.assertNotIn("provider_response", str(data))
        self.assertNotIn("private-reference", str(data))

    def test_card_exposes_only_checkout_client_secret(self):
        from .serializers import PaymentSerializer

        self.payment.provider = "card"
        self.payment.metadata = {
            "client_secret": "pi_test_secret",
            "provider_response": {"customer": "private"},
            "access_token": "never-return",
        }
        self.payment.save(update_fields=["provider", "metadata", "updated_at"])
        data = PaymentSerializer(self.payment).data
        self.assertEqual(data["metadata"], {"client_secret": "pi_test_secret"})
        self.assertNotIn("private", str(data))
        self.assertNotIn("access_token", str(data))



class PaymentStockReservationTests(APITestCase):
    @patch("payments.views.get_payment_provider")
    def test_verified_success_consumes_reservation_without_restoring_stock(self, get_provider):
        from catalog.models import Category, Product
        from orders.models import OrderItem, StockReservation, StockReservationEvent

        user = User.objects.create_user(username="stock-payment-buyer", email="stock-payment-buyer@example.test")
        self.client.force_authenticate(user)
        category = Category.objects.create(name="Payment Stock", slug="payment-stock")
        product = Product.objects.create(
            name="Payment stock item", slug="payment-stock-item",
            category=category, sku="PAYMENT-STOCK-001",
            price=Decimal("50000.00"), currency="UGX", stock_quantity=1,
            status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=user, currency="UGX", subtotal=Decimal("50000.00"),
            total=Decimal("50000.00"), payment_method="mtn_momo",
        )
        item = OrderItem.objects.create(
            order=order, product=product, product_name=product.name,
            unit_price=product.price, quantity=1,
        )
        reservation = StockReservation.objects.create(
            order_item=item, quantity=1,
        )
        payment = Payment.objects.create(
            order=order, user=user, provider="mtn_momo",
            reference="mtn-stock-consume", amount=order.total, currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"external_id": "ENOCK-STOCK-CONSUME"},
        )
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCESSFUL",
            "provider_response": {
                "amount": "50000", "currency": "UGX",
                "externalId": "ENOCK-STOCK-CONSUME",
            },
        }
        get_provider.return_value = provider

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")
        self.assertEqual(response.status_code, 200)
        reservation.refresh_from_db()
        product.refresh_from_db()
        self.assertEqual(reservation.state, StockReservation.State.CONSUMED)
        self.assertEqual(product.stock_quantity, 1)
        self.assertTrue(StockReservationEvent.objects.filter(
            reservation=reservation,
            event_type=StockReservationEvent.EventType.CONSUMED,
        ).exists())

class VerifiedPaymentConfirmationServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="shared-payment-service-user",
            email="shared-payment-service@example.test",
        )
        self.actor = User.objects.create_user(
            username="shared-payment-service-actor",
            email="shared-payment-actor@example.test",
        )
        self.order = Order.objects.create(
            user=self.user,
            status=Order.Status.PENDING,
            currency="UGX",
            subtotal=Decimal("12000.00"),
            total=Decimal("12000.00"),
            payment_method="mtn_momo",
        )
        self.payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="SHARED-PAYMENT-REF-001",
            amount=Decimal("12000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
        )

    def test_shared_confirmation_is_idempotent(self):
        from payments.services import confirm_verified_order_payment

        first = confirm_verified_order_payment(
            payment=self.payment,
            order=self.order,
            actor=self.actor,
            provider_result={"provider_status": "SUCCESSFUL"},
        )
        second = confirm_verified_order_payment(
            payment=first,
            order=self.order,
            actor=self.actor,
            provider_result={"provider_status": "SUCCESSFUL"},
        )
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(self.order.status, Order.Status.PAID)
        self.assertEqual(
            PaymentEvent.objects.filter(
                payment=self.payment,
                event_type=PaymentEvent.EventType.SUCCEEDED,
            ).count(),
            1,
        )
        self.assertEqual(second.pk, self.payment.pk)

    def test_shared_confirmation_requires_payment_provider_to_match_order_method(self):
        from django.core.exceptions import ValidationError
        from payments.services import confirm_verified_order_payment

        self.payment.provider = "airtel_money"
        self.payment.save(update_fields=["provider", "updated_at"])
        with self.assertRaises(ValidationError):
            confirm_verified_order_payment(
                payment=self.payment, order=self.order, actor=self.actor,
                provider_result={"provider_status": "SUCCESSFUL"},
            )
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)

    def test_confirmation_stores_only_allowlisted_provider_status(self):
        from payments.services import confirm_verified_order_payment

        confirm_verified_order_payment(
            payment=self.payment, order=self.order, actor=self.actor,
            provider_result={"provider_status": "SUCCESSFUL", "access_token": "secret", "payer": "private"},
        )
        self.payment.refresh_from_db()
        self.assertEqual(
            self.payment.metadata["verified_provider_status"],
            {"status": "SUCCESSFUL"},
        )
        self.assertNotIn("access_token", str(self.payment.metadata))
        self.assertNotIn("private", str(self.payment.metadata))
    def test_shared_confirmation_rejects_amount_mismatch(self):
        from django.core.exceptions import ValidationError
        from payments.services import confirm_verified_order_payment

        self.payment.amount = Decimal("1.00")
        self.payment.save(update_fields=["amount", "updated_at"])
        with self.assertRaises(ValidationError):
            confirm_verified_order_payment(
                payment=self.payment,
                order=self.order,
                actor=self.actor,
                provider_result={"provider_status": "SUCCESSFUL"},
            )
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, Order.Status.PENDING)


class CODCashRecordModelTests(TestCase):
    def setUp(self):
        from shipping.models import Shipment
        from .models import CODCashDeclaration, CODDeposit, CODReconciliation

        self.CODCashDeclaration = CODCashDeclaration
        self.CODDeposit = CODDeposit
        self.CODReconciliation = CODReconciliation
        self.courier = User.objects.create_user(username="cod-courier", email="cod-courier@example.test")
        self.cashier = User.objects.create_user(username="cod-cashier", email="cod-cashier@example.test")
        self.approver = User.objects.create_user(username="cod-approver", email="cod-approver@example.test")
        self.buyer = User.objects.create_user(username="cod-buyer", email="cod-buyer@example.test")
        self.order = Order.objects.create(
            user=self.buyer, currency="UGX", subtotal=Decimal("25000.00"),
            total=Decimal("28000.00"), shipping_fee=Decimal("3000.00"),
            payment_method="cash_on_delivery",
        )
        self.shipment = Shipment.objects.create(order=self.order)
        self.declaration = self.CODCashDeclaration.objects.create(
            order=self.order, shipment=self.shipment, courier=self.courier,
            declared_amount=Decimal("28000.00"), currency="UGX",
            expected_order_total=Decimal("28000.00"), expected_currency="UGX",
            collected_at=timezone.now(), evidence_reference="courier-declaration-001",
        )
        self.deposit = self.CODDeposit.objects.create(
            provider="bank", provider_reference="BANK-COD-DEP-001",
            destination_code="ETG-CENTRAL-UGX", amount=Decimal("28000.00"),
            currency="UGX", deposited_at=timezone.now(),
            statement_evidence_reference="statement-line-001", recorded_by=self.cashier,
        )

    def test_reconciliation_snapshot_is_unique_and_pending_by_default(self):
        from .models import CODReconciliation

        item = CODReconciliation.objects.create(
            declaration=self.declaration, deposit=self.deposit,
            matched_amount=Decimal("28000.00"), currency="UGX",
            recorded_by=self.cashier,
        )
        self.assertEqual(item.status, CODReconciliation.Status.PENDING)
        with self.assertRaises(Exception):
            CODReconciliation.objects.create(
                declaration=self.declaration, deposit=self.deposit,
                matched_amount=Decimal("28000.00"), currency="UGX",
                recorded_by=self.cashier,
            )

    def test_declaration_and_deposit_are_immutable(self):
        with self.assertRaises(ValueError):
            self.declaration.save()
        with self.assertRaises(ValueError):
            self.deposit.save()
        with self.assertRaises(ValueError):
            self.declaration.delete()
        with self.assertRaises(ValueError):
            self.deposit.delete()

    def test_reconciliation_requires_complete_approval_state(self):
        from django.db import IntegrityError, transaction
        from .models import CODReconciliation

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CODReconciliation.objects.create(
                    declaration=self.declaration, deposit=self.deposit,
                    matched_amount=Decimal("28000.00"), currency="UGX",
                    recorded_by=self.cashier, status=CODReconciliation.Status.APPROVED,
                )

    def test_reconciliation_event_is_append_only(self):
        from .models import CODReconciliation, CODReconciliationEvent

        item = CODReconciliation.objects.create(
            declaration=self.declaration, deposit=self.deposit,
            matched_amount=Decimal("28000.00"), currency="UGX",
            recorded_by=self.cashier,
        )
        event = CODReconciliationEvent.objects.create(
            reconciliation=item, action="submitted", actor=self.cashier,
            note="Awaiting independent review.",
        )
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()


class CODCashServiceFlowTests(TestCase):
    def setUp(self):
        from shipping.courier_earnings import create_courier_earning_for_delivery
        from shipping.models import (
            CourierDispatchJob, DeliveryPartnerApplication, DeliveryProof, Shipment,
        )

        self.customer = User.objects.create_user(username="cod-flow-customer", email="cod-flow-customer@example.test")
        self.courier = User.objects.create_user(username="cod-flow-courier", email="cod-flow-courier@example.test")
        self.delivery_actor = User.objects.create_user(username="cod-flow-delivery", email="cod-flow-delivery@example.test")
        self.cashier = User.objects.create_user(username="cod-flow-cashier", email="cod-flow-cashier@example.test")
        self.requester = User.objects.create_user(username="cod-flow-requester", email="cod-flow-requester@example.test")
        self.approver = User.objects.create_user(username="cod-flow-approver", email="cod-flow-approver@example.test")
        self.allocation_approver = User.objects.create_user(username="cod-flow-allocation-approver", email="cod-flow-allocation-approver@example.test")
        self.order = Order.objects.create(
            user=self.customer, status=Order.Status.DELIVERED,
            currency="UGX", subtotal=Decimal("25000.00"),
            shipping_fee=Decimal("3000.00"), total=Decimal("28000.00"),
            payment_method="cash_on_delivery",
        )
        self.shipment = Shipment.objects.create(
            order=self.order, status=Shipment.Status.DELIVERED,
        )
        DeliveryProof.objects.create(
            shipment=self.shipment, recipient_name="Buyer",
            method=DeliveryProof.Method.RECIPIENT, recorded_by=self.delivery_actor,
        )
        application = DeliveryPartnerApplication.objects.create(
            user=self.courier, full_name="COD Courier",
            phone="+256700000301",
            transport_mode=DeliveryPartnerApplication.TransportMode.BICYCLE,
            service_area="Butaleja", terms_accepted=True,
            status=DeliveryPartnerApplication.Status.APPROVED,
        )
        CourierDispatchJob.objects.create(
            shipment=self.shipment, status=CourierDispatchJob.Status.ACCEPTED,
            opened_by=self.delivery_actor, accepted_by=application,
            accepted_at=timezone.now(),
        )
        self.earning = create_courier_earning_for_delivery(
            self.shipment.pk, actor=self.delivery_actor,
        )

    def test_duplicate_cash_declaration_is_rejected_without_duplicate_audit(self):
        from django.core.exceptions import ValidationError
        from payments.cod_services import submit_cod_cash_declaration
        from group_finance.models import FinanceAuditEvent

        first = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=Decimal("28000.00"), currency="UGX",
            collected_at=timezone.now(),
            evidence_reference="COD-DECLARATION-DUPLICATE-01",
        )
        self.assertIsNotNone(first.pk)
        audit_count = FinanceAuditEvent.objects.filter(
            entity_type="cod_cash_declaration", object_id=first.pk,
            action="submitted",
        ).count()

        with self.assertRaisesRegex(ValidationError, "already been submitted"):
            submit_cod_cash_declaration(
                shipment_id=self.shipment.pk, courier=self.courier,
                amount=Decimal("28000.00"), currency="UGX",
                collected_at=timezone.now(),
                evidence_reference="COD-DECLARATION-DUPLICATE-02",
            )

        self.assertEqual(
            FinanceAuditEvent.objects.filter(
                entity_type="cod_cash_declaration", object_id=first.pk,
                action="submitted",
            ).count(),
            audit_count,
        )
        self.assertEqual(
            FinanceAuditEvent.objects.filter(
                entity_type="cod_cash_declaration", action="submitted",
            ).count(),
            1,
        )

    def test_end_to_end_reconciliation_confirms_cod_payment_once(self):
        from django.test import override_settings
        from .cod_services import (
            approve_cod_reconciliation, create_cod_reconciliation,
            decide_cod_deposit_allocation, record_cod_central_deposit, submit_cod_cash_declaration,
        )

        declaration = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=Decimal("28000.00"), currency="UGX",
            collected_at=timezone.now(),
            evidence_reference="COD-DECLARATION-FLOW-01",
        )
        self.assertEqual(declaration.expected_order_total, self.order.total)
        self.assertEqual(Payment.objects.filter(order=self.order).count(), 0)

        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            deposit = record_cod_central_deposit(
                actor=self.cashier, provider="bank",
                provider_reference="COD-DEPOSIT-FLOW-01",
                destination_code="ETG-CENTRAL-UGX",
                amount=Decimal("28000.00"), currency="UGX",
                deposited_at=timezone.now(),
                statement_evidence_reference="BANK-STATEMENT-FLOW-01",
            )
            reconciliation = create_cod_reconciliation(
                actor=self.requester,
                declaration_id=declaration.pk, deposit_id=deposit.pk,
            )
            self.assertEqual(reconciliation.status, reconciliation.Status.PENDING)
            self.assertEqual(Payment.objects.filter(order=self.order).count(), 0)

            allocation = reconciliation.allocations.get()
            decide_cod_deposit_allocation(
                allocation_id=allocation.pk, actor=self.allocation_approver,
                decision="approve", note="Deposit statement checked independently.",
            )
            approved = approve_cod_reconciliation(
                reconciliation_id=reconciliation.pk,
                actor=self.approver,
                note="Verified against central bank statement.",
            )

        payment = Payment.objects.get(order=self.order)
        self.order.refresh_from_db()
        self.assertEqual(approved.status, approved.Status.APPROVED)
        self.assertEqual(approved.payment_id, payment.pk)
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(payment.provider, "cash_on_delivery")
        self.assertEqual(payment.amount, Decimal("28000.00"))
        self.assertEqual(self.order.status, Order.Status.DELIVERED)
        self.assertEqual(
            PaymentEvent.objects.filter(
                payment=payment, event_type=PaymentEvent.EventType.SUCCEEDED,
            ).count(),
            1,
        )
        from group_finance.models import FinanceAuditEvent
        self.assertEqual(FinanceAuditEvent.objects.filter(entity_type="cod_cash_declaration", action="submitted").count(), 1)
        self.assertEqual(FinanceAuditEvent.objects.filter(entity_type="cod_deposit", action="recorded").count(), 1)
        self.assertEqual(FinanceAuditEvent.objects.filter(entity_type="cod_reconciliation", action="approved").count(), 1)

    def test_multiple_deposits_can_fully_fund_one_cod_order(self):
        from datetime import timedelta
        from django.test import override_settings
        from .cod_services import (
            add_cod_deposit_allocation, approve_cod_reconciliation,
            create_cod_reconciliation, record_cod_central_deposit,
            submit_cod_cash_declaration,
        )
        collected = self.shipment.created_at
        declaration = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=Decimal("28000.00"), currency="UGX",
            collected_at=collected, evidence_reference="COD-MULTI-DECL-01",
        )
        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            first = record_cod_central_deposit(
                actor=self.cashier, provider="bank", provider_reference="COD-MULTI-DEP-01",
                destination_code="ETG-CENTRAL-UGX", amount=Decimal("10000.00"),
                currency="UGX", deposited_at=timezone.now(),
                statement_evidence_reference="BANK-MULTI-STATEMENT-01",
            )
            second = record_cod_central_deposit(
                actor=self.cashier, provider="bank", provider_reference="COD-MULTI-DEP-02",
                destination_code="ETG-CENTRAL-UGX", amount=Decimal("18000.00"),
                currency="UGX", deposited_at=timezone.now(),
                statement_evidence_reference="BANK-MULTI-STATEMENT-02",
            )
            reconciliation = create_cod_reconciliation(
                actor=self.requester, declaration_id=declaration.pk,
                deposit_id=first.pk, amount=Decimal("10000.00"),
            )
            second_allocation = add_cod_deposit_allocation(
                reconciliation_id=reconciliation.pk, deposit_id=second.pk,
                amount=Decimal("18000.00"), actor=self.requester,
            )
            from .cod_services import decide_cod_deposit_allocation
            first_allocation = reconciliation.allocations.first()
            from django.core.exceptions import ValidationError
            with self.assertRaises(ValidationError):
                decide_cod_deposit_allocation(
                    allocation_id=first_allocation.pk, actor=self.requester,
                    decision="approve", note="Attempted self-approval.",
                )
            for allocation in reconciliation.allocations.all():
                decide_cod_deposit_allocation(
                    allocation_id=allocation.pk, actor=self.allocation_approver,
                    decision="approve", note="Independently checked against bank statement.",
                )
            approved = approve_cod_reconciliation(
                reconciliation_id=reconciliation.pk, actor=self.approver,
                note="Both deposits independently checked against statements.",
            )
        from .models import CODDepositAllocation
        self.assertEqual(approved.status, approved.Status.APPROVED)
        self.assertEqual(CODDepositAllocation.objects.filter(
            reconciliation=approved, status=CODDepositAllocation.Status.APPROVED,
        ).count(), 2)
        self.assertEqual(Payment.objects.filter(order=self.order, status=Payment.Status.SUCCEEDED).count(), 1)

    def test_legacy_allocation_currency_mismatch_is_rejected_before_payment(self):
        from django.core.exceptions import ValidationError
        from django.test import override_settings
        from .cod_services import (
            approve_cod_reconciliation, create_cod_reconciliation,
            decide_cod_deposit_allocation, record_cod_central_deposit,
            submit_cod_cash_declaration,
        )
        from .models import CODDepositAllocation

        declaration = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=self.order.total, currency="UGX", collected_at=timezone.now(),
            evidence_reference="COD-CURRENCY-DECL-01",
        )
        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            deposit = record_cod_central_deposit(
                actor=self.cashier, provider="bank",
                provider_reference="COD-CURRENCY-DEP-01",
                destination_code="ETG-CENTRAL-UGX", amount=self.order.total,
                currency="UGX", deposited_at=timezone.now(),
                statement_evidence_reference="BANK-CURRENCY-STATEMENT-01",
            )
            reconciliation = create_cod_reconciliation(
                actor=self.requester, declaration_id=declaration.pk,
                deposit_id=deposit.pk,
            )
            allocation = reconciliation.allocations.get()
            CODDepositAllocation.objects.filter(pk=allocation.pk).update(currency="USD")
            with self.assertRaises(ValidationError):
                decide_cod_deposit_allocation(
                    allocation_id=allocation.pk, actor=self.allocation_approver,
                    decision="approve", note="Currency mismatch must fail.",
                )
            CODDepositAllocation.objects.filter(pk=allocation.pk).update(currency="UGX")
            decide_cod_deposit_allocation(
                allocation_id=allocation.pk, actor=self.allocation_approver,
                decision="approve", note="Currency independently verified.",
            )
            type(deposit).objects.filter(pk=deposit.pk).update(currency="USD")
            with self.assertRaises(ValidationError):
                approve_cod_reconciliation(
                    reconciliation_id=reconciliation.pk, actor=self.approver,
                    note="Mismatched legacy deposit currency must not confirm payment.",
                )
        self.assertFalse(Payment.objects.filter(order=self.order).exists())

    def test_one_central_deposit_can_fund_multiple_cod_orders_without_overallocation(self):
        from datetime import timedelta
        from django.test import override_settings
        from shipping.models import DeliveryProof, Shipment
        from .cod_services import create_cod_reconciliation, record_cod_central_deposit, submit_cod_cash_declaration
        from .models import CODDeposit
        collected = self.shipment.created_at
        second_customer = User.objects.create_user(username="cod-second-customer", email="cod-second-customer@example.test")
        second_courier = User.objects.create_user(username="cod-second-courier", email="cod-second-courier@example.test")
        second_delivery_actor = User.objects.create_user(username="cod-second-delivery", email="cod-second-delivery@example.test")
        second_order = Order.objects.create(
            user=second_customer, status=Order.Status.DELIVERED, currency="UGX",
            subtotal=Decimal("20000.00"), total=Decimal("20000.00"),
            payment_method="cash_on_delivery",
        )
        second_shipment = Shipment.objects.create(order=second_order, status=Shipment.Status.DELIVERED)
        DeliveryProof.objects.create(
            shipment=second_shipment, recipient_name="Second Buyer",
            method=DeliveryProof.Method.RECIPIENT, recorded_by=second_delivery_actor,
        )
        first_declaration = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=Decimal("28000.00"), currency="UGX",
            collected_at=collected, evidence_reference="COD-SHARED-DECL-01",
        )
        from .models import CODCashDeclaration
        second_declaration = CODCashDeclaration.objects.create(
            order=second_order, shipment=second_shipment, courier=second_courier,
            declared_amount=Decimal("20000.00"), currency="UGX",
            expected_order_total=Decimal("20000.00"), expected_currency="UGX",
            collected_at=collected, evidence_reference="COD-SHARED-DECL-02",
        )
        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            deposit = record_cod_central_deposit(
                actor=self.cashier, provider="bank", provider_reference="COD-SHARED-DEP-01",
                destination_code="ETG-CENTRAL-UGX", amount=Decimal("50000.00"),
                currency="UGX", deposited_at=timezone.now(),
                statement_evidence_reference="BANK-SHARED-STATEMENT-01",
            )
            first_recon = create_cod_reconciliation(
                actor=self.requester, declaration_id=first_declaration.pk,
                deposit_id=deposit.pk, amount=Decimal("28000.00"),
            )
            second_recon = create_cod_reconciliation(
                actor=self.requester, declaration_id=second_declaration.pk,
                deposit_id=deposit.pk, amount=Decimal("20000.00"),
            )
        deposit.refresh_from_db()
        self.assertEqual(first_recon.deposit_id, deposit.pk)
        self.assertEqual(second_recon.deposit_id, deposit.pk)
        self.assertEqual(deposit.available_amount, Decimal("2000.00"))

    def test_partial_funding_cannot_confirm_cod_payment(self):
        from datetime import timedelta
        from django.core.exceptions import ValidationError
        from django.test import override_settings
        from .cod_services import approve_cod_reconciliation, create_cod_reconciliation, record_cod_central_deposit, submit_cod_cash_declaration
        collected = self.shipment.created_at
        declaration = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=Decimal("28000.00"), currency="UGX",
            collected_at=collected, evidence_reference="COD-PARTIAL-DECL-01",
        )
        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            deposit = record_cod_central_deposit(
                actor=self.cashier, provider="bank", provider_reference="COD-PARTIAL-DEP-01",
                destination_code="ETG-CENTRAL-UGX", amount=Decimal("10000.00"),
                currency="UGX", deposited_at=timezone.now(),
                statement_evidence_reference="BANK-PARTIAL-STATEMENT-01",
            )
            reconciliation = create_cod_reconciliation(
                actor=self.requester, declaration_id=declaration.pk,
                deposit_id=deposit.pk, amount=Decimal("10000.00"),
            )
            with self.assertRaises(ValidationError):
                approve_cod_reconciliation(
                    reconciliation_id=reconciliation.pk, actor=self.approver,
                    note="Attempt to approve a partially funded order.",
                )
        self.assertFalse(Payment.objects.filter(order=self.order).exists())

    def test_cod_payment_cannot_be_confirmed_without_approved_reconciliation(self):
        from django.core.exceptions import ValidationError
        from payments.services import confirm_verified_order_payment

        payment = Payment.objects.create(
            order=self.order, user=self.customer, provider="cash_on_delivery",
            reference="COD-UNRECONCILED-001", amount=self.order.total,
            currency="UGX", status=Payment.Status.PENDING,
        )
        with self.assertRaises(ValidationError):
            confirm_verified_order_payment(
                payment=payment, order=self.order, actor=self.approver,
                provider_result={"provider_status": "COD_RECONCILED"},
            )
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_cod_payment_cannot_be_confirmed_while_order_is_pending(self):
        from django.core.exceptions import ValidationError
        from payments.services import confirm_verified_order_payment

        self.order.status = Order.Status.PENDING
        self.order.save(update_fields=["status", "updated_at"])
        payment = Payment.objects.create(
            order=self.order, user=self.customer, provider="cash_on_delivery",
            reference="COD-PENDING-ORDER-001", amount=self.order.total,
            currency="UGX", status=Payment.Status.PENDING,
        )
        with self.assertRaises(ValidationError):
            confirm_verified_order_payment(
                payment=payment, order=self.order, actor=self.approver,
                provider_result={"provider_status": "COD_RECONCILED"},
            )

    def test_already_succeeded_cod_payment_still_requires_reconciliation(self):
        from django.core.exceptions import ValidationError
        from payments.services import confirm_verified_order_payment

        payment = Payment.objects.create(
            order=self.order, user=self.customer, provider="cash_on_delivery",
            reference="COD-MANUAL-SUCCEEDED-001", amount=self.order.total,
            currency="UGX", status=Payment.Status.SUCCEEDED,
        )
        with self.assertRaises(ValidationError):
            confirm_verified_order_payment(
                payment=payment, order=self.order, actor=self.approver,
                provider_result={"provider_status": "COD_RECONCILED"},
            )
    def test_cod_declaration_requires_the_assigned_courier(self):
        from django.core.exceptions import ValidationError
        from .cod_services import submit_cod_cash_declaration

        with self.assertRaises(ValidationError):
            submit_cod_cash_declaration(
                shipment_id=self.shipment.pk, courier=self.customer,
                amount=Decimal("28000.00"), currency="UGX",
                collected_at=timezone.now(), evidence_reference="wrong-courier",
            )

    def test_unapproved_central_destination_cannot_be_recorded(self):
        from django.core.exceptions import ValidationError
        from django.test import override_settings
        from .cod_services import record_cod_central_deposit

        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=()):
            with self.assertRaises(ValidationError):
                record_cod_central_deposit(
                    actor=self.cashier, provider="bank",
                    provider_reference="COD-DEPOSIT-NO-DEST",
                    destination_code="ETG-CENTRAL-UGX",
                    amount=Decimal("28000.00"), currency="UGX",
                    deposited_at=timezone.now(),
                    statement_evidence_reference="statement-reference",
                )


    def _create_pending_cod_reconciliation(self, suffix):
        from django.test import override_settings
        from .cod_services import create_cod_reconciliation, record_cod_central_deposit, submit_cod_cash_declaration

        declaration = submit_cod_cash_declaration(
            shipment_id=self.shipment.pk, courier=self.courier,
            amount=self.order.total, currency="UGX", collected_at=timezone.now(),
            evidence_reference=f"COD-DECL-{suffix}",
        )
        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            deposit = record_cod_central_deposit(
                actor=self.cashier, provider="bank",
                provider_reference=f"COD-DEPOSIT-{suffix}",
                destination_code="ETG-CENTRAL-UGX", amount=self.order.total,
                currency="UGX", deposited_at=timezone.now(),
                statement_evidence_reference=f"BANK-STATEMENT-{suffix}",
            )
            reconciliation = create_cod_reconciliation(
                actor=self.requester, declaration_id=declaration.pk,
                deposit_id=deposit.pk,
            )
        return reconciliation

    def test_reconciliation_cannot_be_rejected_after_any_allocation_is_approved(self):
        from django.test import override_settings
        from django.core.exceptions import ValidationError
        from .cod_services import decide_cod_deposit_allocation, reject_cod_reconciliation

        reconciliation = self._create_pending_cod_reconciliation("APPROVED-ALLOC")
        allocation = reconciliation.allocations.get()
        with override_settings(ETG_COD_APPROVED_DESTINATION_CODES=("ETG-CENTRAL-UGX",)):
            decide_cod_deposit_allocation(
                allocation_id=allocation.pk, actor=self.allocation_approver,
                decision="approve", note="Bank statement independently verified.",
            )
            with self.assertRaises(ValidationError):
                reject_cod_reconciliation(
                    reconciliation_id=reconciliation.pk,
                    actor=User.objects.create_user(
                        username="cod-reject-after-alloc", email="cod-reject-after-alloc@example.test"
                    ),
                    note="Attempt to reject after approval.",
                )
        reconciliation.refresh_from_db()
        self.assertEqual(reconciliation.status, reconciliation.Status.PENDING)
        self.assertEqual(allocation.__class__.objects.get(pk=allocation.pk).status, "approved")

    def test_rejected_allocation_releases_deposit_balance(self):
        from django.test import override_settings
        from .cod_services import decide_cod_deposit_allocation

        reconciliation = self._create_pending_cod_reconciliation("RELEASE-BALANCE")
        allocation = reconciliation.allocations.get()
        deposit = allocation.deposit
        self.assertEqual(deposit.available_amount, Decimal("0"))
        decide_cod_deposit_allocation(
            allocation_id=allocation.pk,
            actor=User.objects.create_user(
                username="cod-independent-allocation-reject",
                email="cod-independent-allocation-reject@example.test",
            ),
            decision="reject",
            note="Deposit line did not match the courier remittance evidence.",
        )
        deposit.refresh_from_db()
        self.assertEqual(deposit.available_amount, deposit.amount)

    def test_allocation_cannot_be_decided_after_reconciliation_rejection(self):
        from django.core.exceptions import ValidationError
        from .cod_services import decide_cod_deposit_allocation, reject_cod_reconciliation

        reconciliation = self._create_pending_cod_reconciliation("REJECTED-RECON")
        allocation = reconciliation.allocations.get()
        reject_cod_reconciliation(
            reconciliation_id=reconciliation.pk,
            actor=User.objects.create_user(
                username="cod-independent-reject", email="cod-independent-reject@example.test"
            ),
            note="Supporting bank evidence did not reconcile.",
        )
        with self.assertRaises(ValidationError):
            decide_cod_deposit_allocation(
                allocation_id=allocation.pk, actor=self.allocation_approver,
                decision="approve", note="Late approval must be blocked.",
            )


    def test_allocation_cannot_be_decided_twice_or_create_duplicate_events(self):
        from django.core.exceptions import ValidationError
        from .cod_services import decide_cod_deposit_allocation
        from .models import CODDepositAllocation, CODDepositAllocationEvent

        reconciliation = self._create_pending_cod_reconciliation("DOUBLE-DECISION")
        allocation = reconciliation.allocations.get()
        reviewer = User.objects.create_user(
            username="cod-double-decision-reviewer",
            email="cod-double-decision-reviewer@example.test",
        )
        decide_cod_deposit_allocation(
            allocation_id=allocation.pk, actor=reviewer,
            decision="reject", note="Statement evidence did not match.",
        )
        with self.assertRaises(ValidationError):
            decide_cod_deposit_allocation(
                allocation_id=allocation.pk, actor=reviewer,
                decision="approve", note="Attempted second decision.",
            )
        allocation.refresh_from_db()
        self.assertEqual(allocation.status, CODDepositAllocation.Status.REJECTED)
        self.assertEqual(
            CODDepositAllocationEvent.objects.filter(allocation=allocation).count(), 2
        )
        self.assertEqual(
            CODDepositAllocationEvent.objects.filter(
                allocation=allocation, action=CODDepositAllocation.Status.APPROVED
            ).count(), 0
        )


class CODAllocationAPIPermissionTests(APITestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        from users.access_control import division_group_name
        self.viewer = User.objects.create_user(
            username="cod-api-finance-viewer", email="cod-api-finance-viewer@example.test",
            password="Test-password-123", is_staff=True,
        )
        self.staff = User.objects.create_user(
            username="cod-api-finance-staff", email="cod-api-finance-staff@example.test",
            password="Test-password-123", is_staff=True,
        )
        self.supervisor = User.objects.create_user(
            username="cod-api-finance-supervisor", email="cod-api-finance-supervisor@example.test",
            password="Test-password-123", is_staff=True,
        )
        for user, role in ((self.viewer, "viewer"), (self.staff, "staff"), (self.supervisor, "supervisor")):
            group, _ = Group.objects.get_or_create(name=division_group_name("finance", role))
            user.groups.add(group)

    def test_finance_viewer_can_read_cod_queue(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get("/api/admin/group-finance/cod-reconciliations/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("unallocated_deposits", response.data)

    def test_finance_staff_can_read_finance_queue(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/admin/group-finance/cod-reconciliations/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("unallocated_deposits", response.data)

    def test_non_finance_user_cannot_create_central_deposit(self):
        outsider = User.objects.create_user(
            username="cod-api-outsider", email="cod-api-outsider@example.test",
            password="Test-password-123", is_staff=True,
        )
        self.client.force_authenticate(outsider)
        response = self.client.post(
            "/api/admin/group-finance/cod-deposits/",
            {"provider":"bank","provider_reference":"API-REF-1",
             "destination_code":"ETG-CENTRAL-UGX","amount":"10000.00",
             "currency":"UGX","deposited_at":timezone.now().isoformat(),
             "statement_evidence_reference":"BANK-STATEMENT-API-1"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_finance_supervisor_can_reach_allocation_decision_endpoint(self):
        self.client.force_authenticate(self.supervisor)
        response = self.client.post(
            "/api/admin/group-finance/cod-allocations/999999/approve/",
            {"note":"Independent review."}, format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["detail"], "COD allocation not found.")


class CODDepositReversalTests(TestCase):
    def setUp(self):
        from shipping.models import Shipment
        from .models import CODDeposit

        self.recorder = User.objects.create_user(username="cod-deposit-recorder", email="cod-deposit-recorder@example.test")
        self.supervisor = User.objects.create_user(username="cod-deposit-supervisor", email="cod-deposit-supervisor@example.test")
        self.buyer = User.objects.create_user(username="cod-deposit-buyer", email="cod-deposit-buyer@example.test")
        self.order = Order.objects.create(
            user=self.buyer, currency="UGX", subtotal=Decimal("10000.00"),
            total=Decimal("10000.00"), payment_method="cash_on_delivery",
        )
        self.shipment = Shipment.objects.create(order=self.order)
        self.deposit = CODDeposit.objects.create(
            provider="bank", provider_reference="COD-REVERSAL-TEST-001",
            destination_code="ETG-CENTRAL-UGX", amount=Decimal("10000.00"),
            currency="UGX", deposited_at=timezone.now(),
            statement_evidence_reference="BANK-LINE-REVERSAL-001",
            recorded_by=self.recorder,
        )

    def test_independent_supervisor_can_reverse_unused_deposit_with_audit(self):
        from .cod_services import reverse_cod_deposit
        from .models import CODDeposit, CODDepositEvent

        result = reverse_cod_deposit(
            deposit_id=self.deposit.pk, actor=self.supervisor,
            note="Bank statement confirmed this was a duplicate credit entry.",
        )
        self.deposit.refresh_from_db()
        self.assertEqual(result.status, CODDeposit.Status.REVERSED)
        self.assertEqual(self.deposit.status, CODDeposit.Status.REVERSED)
        event = CODDepositEvent.objects.get(deposit=self.deposit)
        self.assertEqual(event.action, "reversed")
        self.assertEqual(event.actor, self.supervisor)

    def test_deposit_recorder_cannot_reverse_own_record(self):
        from django.core.exceptions import ValidationError
        from .cod_services import reverse_cod_deposit

        with self.assertRaises(ValidationError):
            reverse_cod_deposit(
                deposit_id=self.deposit.pk, actor=self.recorder,
                note="Attempted self reversal.",
            )
        self.deposit.refresh_from_db()
        self.assertEqual(self.deposit.status, "recorded")

    def test_allocated_deposit_cannot_be_reversed_by_deposit_reversal_endpoint(self):
        from django.core.exceptions import ValidationError
        from .cod_services import reverse_cod_deposit
        from .models import CODCashDeclaration, CODReconciliation, CODDepositAllocation

        declaration = CODCashDeclaration.objects.create(
            order=self.order, shipment=self.shipment, courier=self.recorder,
            declared_amount=Decimal("10000.00"), currency="UGX",
            expected_order_total=Decimal("10000.00"), expected_currency="UGX",
            collected_at=timezone.now(), evidence_reference="COD-DECL-REVERSAL-001",
        )
        reconciliation = CODReconciliation.objects.create(
            declaration=declaration, deposit=self.deposit,
            matched_amount=Decimal("10000.00"), currency="UGX",
            recorded_by=self.supervisor,
        )
        CODDepositAllocation.objects.create(
            reconciliation=reconciliation, deposit=self.deposit,
            amount=Decimal("10000.00"), currency="UGX",
            created_by=self.supervisor,
            provider_reference_snapshot=self.deposit.provider_reference,
            statement_evidence_snapshot=self.deposit.statement_evidence_reference,
        )
        with self.assertRaises(ValidationError):
            reverse_cod_deposit(
                deposit_id=self.deposit.pk, actor=User.objects.create_user(username="cod-reversal-independent", email="cod-reversal-independent@example.test"),
                note="Attempted to reverse an allocated deposit.",
            )
        self.deposit.refresh_from_db()
        self.assertEqual(self.deposit.status, "recorded")


    def test_reversed_cod_deposit_cannot_be_reversed_twice(self):
        from django.core.exceptions import ValidationError
        from .cod_services import reverse_cod_deposit
        from .models import CODDeposit, CODDepositEvent

        reverse_cod_deposit(
            deposit_id=self.deposit.pk, actor=self.supervisor,
            note="Independent review confirmed duplicate bank statement credit.",
        )
        with self.assertRaises(ValidationError):
            reverse_cod_deposit(
                deposit_id=self.deposit.pk, actor=self.supervisor,
                note="Attempted duplicate reversal.",
            )
        self.deposit.refresh_from_db()
        self.assertEqual(self.deposit.status, CODDeposit.Status.REVERSED)
        self.assertEqual(CODDepositEvent.objects.filter(deposit=self.deposit).count(), 1)


class CODAdditionalAllocationValidationTests(TestCase):
    def test_additional_deposit_cannot_predate_cash_collection(self):
        from django.core.exceptions import ValidationError
        from orders.models import Order
        from shipping.models import DeliveryProof, Shipment
        from .cod_services import add_cod_deposit_allocation
        from .models import CODCashDeclaration, CODDeposit, CODReconciliation

        buyer = User.objects.create_user(username="cod-extra-buyer", email="cod-extra-buyer@example.test")
        courier = User.objects.create_user(username="cod-extra-courier", email="cod-extra-courier@example.test")
        delivery_actor = User.objects.create_user(username="cod-extra-delivery", email="cod-extra-delivery@example.test")
        deposit_recorder = User.objects.create_user(username="cod-extra-deposit", email="cod-extra-deposit@example.test")
        requester = User.objects.create_user(username="cod-extra-requester", email="cod-extra-requester@example.test")
        allocator = User.objects.create_user(username="cod-extra-allocator", email="cod-extra-allocator@example.test")
        order = Order.objects.create(
            user=buyer, currency="UGX", subtotal=Decimal("10000.00"),
            total=Decimal("10000.00"), payment_method="cash_on_delivery",
        )
        shipment = Shipment.objects.create(order=order, status=Shipment.Status.DELIVERED)
        DeliveryProof.objects.create(
            shipment=shipment, recipient_name="Customer",
            method=DeliveryProof.Method.RECIPIENT, recorded_by=delivery_actor,
        )
        now = timezone.now()
        declaration = CODCashDeclaration.objects.create(
            order=order, shipment=shipment, courier=courier,
            declared_amount=Decimal("10000.00"), currency="UGX",
            expected_order_total=Decimal("10000.00"), expected_currency="UGX",
            collected_at=now, evidence_reference="COD-EXTRA-DECLARATION",
        )
        deposit = CODDeposit.objects.create(
            provider="bank", provider_reference="COD-EXTRA-DEPOSIT",
            destination_code="ETG-CENTRAL-UGX", amount=Decimal("10000.00"),
            currency="UGX", deposited_at=now - timedelta(minutes=5),
            statement_evidence_reference="COD-EXTRA-STATEMENT",
            recorded_by=deposit_recorder,
        )
        reconciliation = CODReconciliation.objects.create(
            declaration=declaration, deposit=deposit,
            matched_amount=Decimal("5000.00"), currency="UGX",
            recorded_by=requester,
        )

        with self.assertRaises(ValidationError):
            add_cod_deposit_allocation(
                reconciliation_id=reconciliation.pk, deposit_id=deposit.pk,
                amount=Decimal("5000.00"), actor=allocator,
            )


class ProviderConfigurationSafetyTests(TestCase):
    @patch("payments.providers._json_request")
    def test_mtn_token_uses_current_target_environment_header_without_grant_payload(self, request):
        from payments.providers import MTNMoMoProvider

        provider = MTNMoMoProvider()
        provider.subscription_key = "sandbox-subscription"
        provider.api_user = "sandbox-user"
        provider.api_key = "sandbox-credential"
        provider.target_environment = "sandbox"
        request.return_value = (200, {"access_token": "sandbox-token"})

        self.assertEqual(provider._token(), "sandbox-token")
        kwargs = request.call_args.kwargs
        self.assertIsNone(kwargs.get("payload"))
        self.assertEqual(kwargs["headers"]["X-Target-Environment"], "sandbox")
        self.assertEqual(kwargs["headers"]["Ocp-Apim-Subscription-Key"], "sandbox-subscription")

    def test_mtn_new_uganda_platform_requires_explicit_live_money_switch_and_new_credentials(self):
        from payments.providers import MTNMoMoProvider

        production_env = {
            "MTN_MOMO_BASE_URL": MTNMoMoProvider.PRODUCTION_BASE_URL,
            "MTN_MOMO_SUBSCRIPTION_KEY": "production-subscription",
            "MTN_MOMO_USER_ID": "production-user-id",
            "MTN_MOMO_CREDENTIAL_TOKEN": "production-credential-token",
            "MTN_MOMO_TARGET_ENVIRONMENT": "mtnuganda",
            "MTN_MOMO_CURRENCY": "UGX",
        }
        with patch.dict("os.environ", {**production_env, "ETG_LIVE_MONEY_ENABLED": "false"}):
            disabled = MTNMoMoProvider()
        self.assertFalse(disabled.configured())

        with patch.dict("os.environ", {**production_env, "ETG_LIVE_MONEY_ENABLED": "true"}):
            enabled = MTNMoMoProvider()
        self.assertTrue(enabled.configured())

        with patch.dict("os.environ", {
            **production_env,
            "MTN_MOMO_BASE_URL": "https://unverified.example",
            "ETG_LIVE_MONEY_ENABLED": "true",
        }):
            wrong_host = MTNMoMoProvider()
        self.assertFalse(wrong_host.configured())

    def test_mtn_sandbox_rejects_ugx_before_contacting_provider(self):
        from payments.providers import MTNMoMoProvider, ProviderError

        provider = MTNMoMoProvider()
        self.assertEqual(provider.currency, "EUR")
        self.assertTrue(provider.supports_currency("EUR"))
        self.assertFalse(provider.supports_currency("UGX"))
        with patch.object(provider, "_token") as token:
            with self.assertRaises(ProviderError):
                provider.collect(
                    amount=Decimal("1000.00"),
                    currency="UGX",
                    phone="256700000000",
                    reference="SANDBOX-UGX-BLOCKED",
                )
            token.assert_not_called()

    def test_airtel_adapter_fails_closed_until_merchant_api_contract_is_verified(self):
        from payments.providers import AirtelMoneyProvider, ProviderError

        provider = AirtelMoneyProvider()
        provider.client_id = "configured-client"
        provider.client_secret = "configured-secret"
        self.assertFalse(provider.configured())
        with patch("payments.providers._json_request") as request:
            with self.assertRaises(ProviderError):
                provider.collect(
                    amount=Decimal("1000.00"),
                    currency="UGX",
                    phone="256700000000",
                    reference="ETG-AIRTEL-TEST-1",
                )
            request.assert_not_called()


class PaymentEndpointOwnershipTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="payment-endpoint-owner",
            email="payment-endpoint-owner@example.test",
        )
        self.other = User.objects.create_user(
            username="payment-endpoint-outsider",
            email="payment-endpoint-outsider@example.test",
        )
        self.order = Order.objects.create(
            user=self.owner,
            currency="UGX",
            subtotal=Decimal("12000.00"),
            total=Decimal("12000.00"),
            shipping_address="Butaleja",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        self.payment = Payment.objects.create(
            order=self.order,
            user=self.owner,
            provider="mtn_momo",
            reference="PRIVATE-PAYMENT-REFERENCE",
            amount=Decimal("12000.00"),
            currency="UGX",
            status=Payment.Status.PENDING,
            metadata={"external_id": "PRIVATE-EXTERNAL-ID"},
        )
        self.client.force_authenticate(self.other)

    def test_unrelated_customer_cannot_refresh_another_users_payment(self):
        with patch("payments.views.get_payment_provider") as get_provider:
            response = self.client.post(
                f"/api/payments/{self.payment.pk}/refresh-status/"
            )
        self.assertEqual(response.status_code, 404)
        get_provider.assert_not_called()
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)

    def test_unrelated_customer_cannot_initialize_payment_for_another_users_order(self):
        with patch("payments.views.get_payment_provider") as get_provider:
            response = self.client.post(
                "/api/payments/initialize/",
                {
                    "order_id": self.order.pk,
                    "provider": "mtn_momo",
                    "phone": "256700000000",
                },
                format="json",
            )
        self.assertEqual(response.status_code, 404)
        get_provider.assert_not_called()
        self.assertEqual(Payment.objects.filter(order=self.order).count(), 1)

    def test_payment_webhook_routes_fail_closed_for_each_supported_provider(self):
        for provider in ("mtn_momo", "airtel_money", "stripe", "card"):
            with self.subTest(provider=provider):
                response = self.client.post(
                    f"/api/payments/webhooks/{provider}/",
                    {"status": "SUCCESSFUL"},
                    format="json",
                )
                self.assertEqual(response.status_code, 503)
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, Order.Status.PENDING)


class PaymentInitializationInputHardeningTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="payment-input-hardening",
            email="payment-input-hardening@example.test",
        )
        self.order = Order.objects.create(
            user=self.user,
            currency="UGX",
            subtotal=Decimal("15000.00"),
            total=Decimal("15000.00"),
            shipping_address="Butaleja",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        self.client.force_authenticate(self.user)

    @patch("payments.views.get_payment_provider")
    def test_inactive_customer_cannot_initialize_payment(self, get_provider):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        response = self.client.post(
            "/api/payments/initialize/",
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "256700000000"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        get_provider.assert_not_called()
        self.assertFalse(Payment.objects.filter(order=self.order).exists())

    @patch("payments.views.get_payment_provider")
    def test_provider_and_phone_must_be_plain_strings(self, get_provider):
        for payload in (
            {"order_id": self.order.pk, "provider": ["mtn_momo"], "phone": "256700000000"},
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": {"number": "256700000000"}},
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "256700000000\\n"},
            {"order_id": self.order.pk, "provider": "mtn_momo", "phone": "１２３４５６７８９"},
        ):
            with self.subTest(payload=payload):
                response = self.client.post("/api/payments/initialize/", payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        get_provider.assert_not_called()
        self.assertFalse(Payment.objects.filter(order=self.order).exists())


class InactiveCustomerPaymentRefreshTests(APITestCase):
    @patch("payments.views.get_payment_provider")
    def test_inactive_customer_cannot_refresh_payment_or_contact_provider(self, get_provider):
        user = User.objects.create_user(
            username="inactive-payment-refresh",
            email="inactive-payment-refresh@example.test",
            is_active=False,
        )
        order = Order.objects.create(
            user=user, currency="UGX", subtotal=Decimal("9000.00"),
            total=Decimal("9000.00"), shipping_address="Butaleja",
            shipping_country="Uganda", payment_method="mtn_momo",
        )
        payment = Payment.objects.create(
            order=order, user=user, provider="mtn_momo",
            reference="INACTIVE-REFRESH-REF", amount=order.total,
            currency="UGX", status=Payment.Status.PENDING,
        )
        self.client.force_authenticate(user)
        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        get_provider.assert_not_called()
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)


class NonFiniteProviderAmountTests(APITestCase):
    @patch("payments.views.get_payment_provider")
    def test_nan_provider_amount_never_confirms_payment(self, get_provider):
        user = User.objects.create_user(
            username="nonfinite-provider-amount",
            email="nonfinite-provider-amount@example.test",
        )
        order = Order.objects.create(
            user=user, currency="UGX", subtotal=Decimal("7000.00"),
            total=Decimal("7000.00"), payment_method="mtn_momo",
        )
        payment = Payment.objects.create(
            order=order, user=user, provider="mtn_momo",
            reference="NONFINITE-AMOUNT-REF", amount=order.total,
            currency="UGX", status=Payment.Status.PENDING,
            metadata={"external_id": "NONFINITE-AMOUNT-ID"},
        )
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCESSFUL",
            "provider_response": {
                "amount": "NaN", "currency": "UGX",
                "externalId": "NONFINITE-AMOUNT-ID",
            },
        }
        get_provider.return_value = provider
        self.client.force_authenticate(user)

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")
        self.assertEqual(response.status_code, 409)
        payment.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(order.status, Order.Status.PENDING)


class StripePaymentCurrencyAndStatusTests(TestCase):
    def test_stripe_minor_units_handle_ugx_legacy_and_zero_decimal_currencies(self):
        from payments.providers import _stripe_minor_units

        self.assertEqual(_stripe_minor_units(Decimal("5000.00"), "UGX"), 500000)
        self.assertEqual(_stripe_minor_units(Decimal("5000"), "JPY"), 5000)
        self.assertEqual(_stripe_minor_units(Decimal("5.00"), "ISK"), 500)
        self.assertEqual(_stripe_minor_units(Decimal("12.34"), "USD"), 1234)
        self.assertEqual(_stripe_minor_units(Decimal("1000000000.00"), "USD"), 100000000000)

    def test_stripe_minor_units_reject_fractional_ugx_and_non_finite_values(self):
        from payments.providers import ProviderError, _stripe_minor_units

        for amount in (Decimal("5.50"), Decimal("NaN"), Decimal("Infinity"), Decimal("0")):
            with self.subTest(amount=amount):
                with self.assertRaises(ProviderError):
                    _stripe_minor_units(amount, "UGX")

    @patch.dict("os.environ", {"STRIPE_SECRET_KEY": "sk_test_placeholder"})
    def test_card_provider_returns_only_checkout_secret_and_reference(self):
        import sys
        from payments.providers import CardProvider

        stripe = Mock()
        stripe.PaymentIntent.create.return_value = Mock(
            id="pi_safe_test", client_secret="pi_safe_test_secret"
        )
        with patch.dict(sys.modules, {"stripe": stripe}):
            result = CardProvider().create_intent(
                amount=Decimal("5000.00"), currency="UGX", reference="ETG-ORDER-1"
            )
        self.assertEqual(result, {
            "reference": "pi_safe_test",
            "client_secret": "pi_safe_test_secret",
        })
        self.assertEqual(stripe.PaymentIntent.create.call_args.kwargs["amount"], 500000)

    @patch.dict("os.environ", {"STRIPE_SECRET_KEY": "sk_test_placeholder"})
    def test_card_provider_recovers_timed_out_intent_by_etg_metadata_reference(self):
        import sys
        from payments.providers import CardProvider

        intent = Mock(
            id="pi_recovered_test",
            client_secret="pi_recovered_secret",
            status="requires_payment_method",
            amount=500000,
            currency="ugx",
            metadata={"enock_reference": "ENOCK-RECOVERY-001"},
        )
        search_result = Mock(data=[intent])
        stripe = Mock()
        stripe.PaymentIntent.search.return_value = search_result
        with patch.dict(sys.modules, {"stripe": stripe}):
            result = CardProvider().status("ENOCK-RECOVERY-001")
        stripe.PaymentIntent.search.assert_called_once_with(
            query="metadata['enock_reference']:'ENOCK-RECOVERY-001'",
            limit=2,
        )
        self.assertEqual(result["reference"], "pi_recovered_test")
        self.assertEqual(result["client_secret"], "pi_recovered_secret")
        self.assertEqual(result["provider_status"], "REQUIRES_PAYMENT_METHOD")

    @patch.dict("os.environ", {"STRIPE_SECRET_KEY": "sk_test_placeholder"})
    def test_card_provider_status_returns_normalized_verified_fields_only(self):
        import sys
        from payments.providers import CardProvider

        stripe = Mock()
        stripe.PaymentIntent.retrieve.return_value = Mock(
            status="succeeded", amount=500000, currency="ugx",
            metadata={"enock_reference": "ETG-ORDER-2"},
        )
        with patch.dict(sys.modules, {"stripe": stripe}):
            result = CardProvider().status("pi_safe_status")
        self.assertEqual(result["provider_status"], "SUCCEEDED")
        self.assertEqual(result["provider_response"], {
            "amount": "5000", "currency": "UGX", "externalId": "ETG-ORDER-2",
        })


class CardPaymentStatusRefreshTests(APITestCase):
    @patch("payments.views.get_payment_provider")
    def test_card_status_lookup_recovers_created_payment_and_checkout_secret(self, get_provider):
        user = User.objects.create_user(
            username="card-recovery-buyer", email="card-recovery-buyer@example.test"
        )
        order = Order.objects.create(
            user=user, currency="UGX", subtotal=Decimal("5000.00"),
            total=Decimal("5000.00"), payment_method="card",
        )
        payment = Payment.objects.create(
            order=order, user=user, provider="card",
            reference="ENOCK-RECOVERY-ORDER-1",
            amount=order.total, currency="UGX", status=Payment.Status.CREATED,
            metadata={"external_id": "ENOCK-RECOVERY-ORDER-1"},
        )
        provider = Mock()
        provider.status.return_value = {
            "reference": "pi_recovered_checkout",
            "client_secret": "pi_recovered_checkout_secret",
            "provider_status": "REQUIRES_PAYMENT_METHOD",
            "provider_response": {
                "amount": "5000", "currency": "UGX",
                "externalId": "ENOCK-RECOVERY-ORDER-1",
            },
        }
        get_provider.return_value = provider
        self.client.force_authenticate(user)

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")
        self.assertEqual(response.status_code, 200, response.data)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.reference, "pi_recovered_checkout")
        self.assertEqual(
            payment.metadata["client_secret"],
            "pi_recovered_checkout_secret",
        )
        self.assertTrue(PaymentEvent.objects.filter(
            payment=payment,
            previous_status=Payment.Status.CREATED,
            current_status=Payment.Status.PENDING,
            safe_metadata__verification_result="provider_reference_recovered",
        ).exists())

    @patch("payments.views.get_payment_provider")
    def test_verified_card_status_confirms_matching_order_without_persisting_raw_payload(self, get_provider):
        from group_finance.models import LedgerAccount, MarketplaceCommissionPostingMap

        user = User.objects.create_user(
            username="card-status-buyer", email="card-status-buyer@example.test"
        )
        clearing = LedgerAccount.objects.create(
            code="CARD-STATUS-CLEAR", name="Card clearing",
            account_type="asset", normal_balance="debit",
        )
        revenue = LedgerAccount.objects.create(
            code="CARD-STATUS-REV", name="Card commission revenue",
            account_type="income", normal_balance="credit",
        )
        payable = LedgerAccount.objects.create(
            code="CARD-STATUS-PAY", name="Card seller payable",
            account_type="liability", normal_balance="credit",
        )
        MarketplaceCommissionPostingMap.objects.create(
            clearing_asset_account=clearing,
            commission_income_account=revenue,
            seller_payable_account=payable,
        )
        order = Order.objects.create(
            user=user, currency="UGX", subtotal=Decimal("5000.00"),
            total=Decimal("5000.00"), shipping_address="Butaleja",
            shipping_country="Uganda", payment_method="card",
        )
        payment = Payment.objects.create(
            order=order, user=user, provider="card", reference="pi_status_test",
            amount=order.total, currency="UGX", status=Payment.Status.PENDING,
            metadata={
                "external_id": "ETG-CARD-ORDER-2",
                "client_secret": "pi_secret",
                "provider_response": {"raw_secret": "legacy-secret"},
                "access_token": "legacy-token",
            },
        )
        provider = Mock()
        provider.status.return_value = {
            "provider_status": "SUCCEEDED",
            "provider_response": {
                "amount": "5000", "currency": "UGX",
                "externalId": "ETG-CARD-ORDER-2",
                "raw_secret": "must-not-be-saved",
            },
        }
        get_provider.return_value = provider
        self.client.force_authenticate(user)

        response = self.client.post(f"/api/payments/{payment.pk}/refresh-status/")
        self.assertEqual(response.status_code, 200, response.data)
        payment.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertNotIn("raw_secret", str(payment.metadata))
        self.assertNotIn("provider_response", payment.metadata)
        self.assertNotIn("access_token", payment.metadata)
        self.assertNotIn("client_secret", payment.metadata)
        self.assertEqual(payment.metadata["verified_provider_status"], {"status": "SUCCEEDED"})


class StripeLiveMoneySafetyTests(TestCase):
    def test_live_stripe_key_is_disabled_without_explicit_live_money_switch(self):
        from payments.providers import CardProvider

        with patch.dict("os.environ", {
            "STRIPE_SECRET_KEY": "sk_live_example",
            "ETG_LIVE_MONEY_ENABLED": "false",
        }):
            self.assertFalse(CardProvider().configured())

    def test_live_stripe_key_requires_and_obeys_explicit_live_money_switch(self):
        from payments.providers import CardProvider

        with patch.dict("os.environ", {
            "STRIPE_SECRET_KEY": "sk_live_example",
            "ETG_LIVE_MONEY_ENABLED": "true",
        }):
            self.assertTrue(CardProvider().configured())

    def test_stripe_test_key_remains_available_with_live_money_disabled(self):
        from payments.providers import CardProvider

        with patch.dict("os.environ", {
            "STRIPE_SECRET_KEY": "sk_test_example",
            "ETG_LIVE_MONEY_ENABLED": "false",
        }):
            self.assertTrue(CardProvider().configured())


class StripeProviderErrorHandlingTests(TestCase):
    @patch.dict("os.environ", {"STRIPE_SECRET_KEY": "sk_test_placeholder"})
    def test_ambiguous_stripe_create_error_is_converted_to_safe_provider_error(self):
        import sys
        from payments.providers import CardProvider, ProviderError

        stripe = Mock()
        stripe.PaymentIntent.create.side_effect = TimeoutError("sensitive network diagnostic")
        with patch.dict(sys.modules, {"stripe": stripe}):
            with self.assertRaisesRegex(ProviderError, "manual status review"):
                CardProvider().create_intent(
                    amount=Decimal("10.00"), currency="USD", reference="ETG-TIMEOUT-1"
                )

class PaymentSerializerSensitiveMetadataTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="payment-serializer-buyer",
            email="payment-serializer-buyer@example.test",
        )
        self.order = Order.objects.create(
            user=self.user,
            currency="UGX",
            subtotal=Decimal("8000.00"),
            total=Decimal("8000.00"),
            payment_method="card",
        )

    def test_card_serializer_exposes_only_checkout_client_secret(self):
        from .serializers import PaymentSerializer

        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="card",
            reference="pi_private_reference",
            amount=self.order.total,
            currency="UGX",
            status=Payment.Status.PENDING,
            customer_phone="+256700000000",
            metadata={
                "client_secret": "pi_checkout_secret",
                "access_token": "must-not-leak",
                "provider_response": {"customer": "private"},
                "raw_webhook": "must-not-leak",
                "external_id": "private-external-id",
            },
        )

        serialized = PaymentSerializer(payment).data
        self.assertEqual(serialized["metadata"], {
            "client_secret": "pi_checkout_secret",
        })
        rendered = str(serialized)
        self.assertNotIn("must-not-leak", rendered)
        self.assertNotIn("private-external-id", rendered)

    def test_mobile_money_serializer_never_exposes_provider_metadata(self):
        from .serializers import PaymentSerializer

        payment = Payment.objects.create(
            order=self.order,
            user=self.user,
            provider="mtn_momo",
            reference="mtn_private_reference",
            amount=self.order.total,
            currency="UGX",
            status=Payment.Status.PENDING,
            customer_phone="+256700000000",
            metadata={
                "access_token": "mobile-token",
                "external_id": "private-mobile-id",
                "provider_response": {"phone": "+256700000000"},
            },
        )

        serialized = PaymentSerializer(payment).data
        self.assertEqual(serialized["metadata"], {})
        self.assertNotIn("mobile-token", str(serialized))
        self.assertNotIn("private-mobile-id", str(serialized))

class PaymentStatusRefreshOwnershipTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="payment-refresh-owner",
            email="payment-refresh-owner@example.test",
            password="Strong-refresh-password-123",
        )
        self.client.force_authenticate(self.user)

    @patch("payments.views.get_payment_provider")
    def test_customer_cannot_refresh_another_customers_payment(self, get_provider):
        other_user = User.objects.create_user(
            username="other-payment-owner",
            email="other-payment-owner@example.test",
            password="Another-strong-password-123",
        )
        other_order = Order.objects.create(
            user=other_user,
            currency="UGX",
            subtotal=Decimal("12000.00"),
            total=Decimal("12000.00"),
            shipping_address="Other customer address",
            shipping_country="Uganda",
            payment_method="mtn_momo",
        )
        other_payment = Payment.objects.create(
            order=other_order,
            user=other_user,
            provider="mtn_momo",
            reference="other-customer-private-reference",
            amount=other_order.total,
            currency=other_order.currency,
            status=Payment.Status.PENDING,
            metadata={"external_id": "OTHER-CUSTOMER-PRIVATE-ID"},
        )

        response = self.client.post(
            f"/api/payments/{other_payment.pk}/refresh-status/"
        )

        self.assertEqual(response.status_code, 404)
        get_provider.assert_not_called()
        other_payment.refresh_from_db()
        self.assertEqual(other_payment.status, Payment.Status.PENDING)

