from decimal import Decimal, InvalidOperation
import uuid

from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.crypto import get_random_string
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from orders.models import Order
from .models import Payment, PaymentEvent
from .providers import ProviderError, get_payment_provider
from .serializers import PaymentSerializer


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Payment.objects.filter(user=self.request.user).select_related("order").order_by("-created_at")

    @action(detail=False, methods=["post"], url_path="initialize")
    @transaction.atomic
    def initialize(self, request):
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)

        order_id = request.data.get("order_id")
        raw_provider = request.data.get("provider", "card")
        if not isinstance(raw_provider, str):
            return Response({"detail": "Provider must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        provider_name = raw_provider.strip().lower() or "card"

        raw_phone = request.data.get("phone", getattr(request.user, "phone", "") or "")
        if not isinstance(raw_phone, str):
            return Response({"detail": "Phone number must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        phone = raw_phone.strip()
        if any(ord(char) < 32 or ord(char) == 127 for char in phone):
            return Response({"detail": "Phone number contains invalid control characters."}, status=status.HTTP_400_BAD_REQUEST)
        if phone and (
            any(char not in "0123456789+ ()-." for char in phone)
            or not 9 <= sum(char in "0123456789" for char in phone) <= 15
        ):
            return Response({"detail": "Enter a valid phone number using 9 to 15 ASCII digits."}, status=status.HTTP_400_BAD_REQUEST)

        if provider_name not in {"mtn_momo", "airtel_money", "card"}:
            return Response({"detail": "Unsupported payment provider."}, status=400)

        try:
            order = Order.objects.select_for_update().get(pk=order_id, user=request.user)
        except (Order.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Order not found."}, status=404)

        if order.payment_method != provider_name:
            return Response({"detail": "Selected provider does not match the order payment method."}, status=400)
        if order.status != Order.Status.PENDING:
            return Response({"detail": "Only pending orders can start payment."}, status=400)
        if provider_name in {"mtn_momo", "airtel_money"} and not phone:
            return Response({"detail": "A valid mobile money phone number is required."}, status=400)

        payment, created = Payment.objects.get_or_create(
            order=order,
            defaults={
                "user": request.user,
                "provider": provider_name,
                "amount": order.total,
                "currency": order.currency,
                "customer_phone": phone,
                "status": Payment.Status.CREATED,
            },
        )
        if created:
            PaymentEvent.objects.create(
                payment=payment,
                event_type=PaymentEvent.EventType.INITIALIZED,
                current_status=payment.status,
                provider_reference=payment.reference,
                note="Payment record created; provider collection has not yet been confirmed.",
            )
        if payment.status == Payment.Status.SUCCEEDED:
            return Response(PaymentSerializer(payment).data)
        if payment.status == Payment.Status.PENDING:
            # Never create a second provider transaction for the same order.
            return Response(PaymentSerializer(payment).data, status=200)
        if payment.status == Payment.Status.REFUNDED:
            return Response({
                "detail": "A refunded payment cannot be retried. Contact Finance if another collection is required."
            }, status=409)
        if payment.provider != provider_name:
            return Response({"detail": "A payment attempt already exists with another provider."}, status=409)
        if not created and payment.status == Payment.Status.CREATED and payment.reference:
            return Response({
                "detail": "A previous provider request may have been submitted. Automatic retry is blocked pending payment review."
            }, status=409)

        try:
            provider = get_payment_provider(provider_name)
            if not provider.configured():
                return Response({
                    "payment": PaymentSerializer(payment).data,
                    "integration_status": "configuration_required",
                    "detail": "Payment provider is not configured. No collection request was sent.",
                }, status=503)
            currency_check = getattr(provider, "supports_currency", None)
            if callable(currency_check) and not currency_check(order.currency):
                return Response({
                    "payment": PaymentSerializer(payment).data,
                    "integration_status": "currency_not_supported",
                    "detail": "The selected payment environment does not support this order currency. No collection request was sent.",
                }, status=400)
        except ProviderError:
            return Response({
                "payment": PaymentSerializer(payment).data,
                "integration_status": "configuration_required",
                "detail": "Payment provider is unavailable or not configured.",
            }, status=503)

        if payment.status == Payment.Status.FAILED:
            previous_reference = payment.reference
            payment.status = Payment.Status.CREATED
            payment.reference = ""
            payment.metadata = {}
            payment.save(update_fields=["status", "reference", "metadata", "updated_at"])
            PaymentEvent.objects.create(
                payment=payment,
                event_type=PaymentEvent.EventType.INITIALIZED,
                previous_status=Payment.Status.FAILED,
                current_status=Payment.Status.CREATED,
                provider_reference=previous_reference,
                note="A new collection attempt was opened after the previous provider attempt was confirmed failed.",
                safe_metadata={"verification_result": "retry_after_verified_failure"},
            )

        existing_metadata = payment.metadata or {}
        if provider_name == "mtn_momo":
            external_id = existing_metadata.get("external_id") or f"ENOCK-{order.pk}-{get_random_string(10).upper()}"
            provider_reference = existing_metadata.get("provider_request_reference") or str(uuid.uuid4())
            payment.reference = provider_reference
            payment.metadata = {
                "external_id": external_id,
                "provider_request_reference": provider_reference,
            }
        else:
            if not payment.reference:
                payment.reference = f"ENOCK-{order.pk}-{get_random_string(10).upper()}"
            external_id = existing_metadata.get("external_id") or payment.reference
            payment.metadata = {"external_id": external_id}
        payment.customer_phone = phone
        payment.save(update_fields=["reference", "customer_phone", "metadata", "updated_at"])

        try:
            if provider_name == "mtn_momo":
                result = provider.collect(
                    amount=order.total,
                    currency=order.currency,
                    phone=phone,
                    reference=payment.reference,
                    external_id=external_id,
                )
            elif provider_name == "airtel_money":
                result = provider.collect(
                    amount=order.total,
                    currency=order.currency,
                    phone=phone,
                    reference=payment.reference,
                )
            else:
                result = provider.create_intent(
                    amount=order.total,
                    currency=order.currency,
                    reference=payment.reference,
                )

            payment.reference = result.get("reference", payment.reference)
            existing_metadata = payment.metadata or {}
            safe_metadata = {
                "external_id": existing_metadata.get("external_id") or payment.reference,
            }
            if provider_name == "card" and result.get("client_secret"):
                safe_metadata["client_secret"] = result["client_secret"]
            payment.metadata = safe_metadata
            payment.status = Payment.Status.PENDING
            payment.save(update_fields=["reference", "metadata", "status", "updated_at"])
            return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)
        except ProviderError:
            PaymentEvent.objects.create(
                payment=payment,
                event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
                previous_status=Payment.Status.CREATED,
                current_status=payment.status,
                provider_reference=payment.reference,
                note="Provider request outcome is uncertain; automatic retry is blocked pending reconciliation.",
                safe_metadata={"verification_result": "initialization_uncertain"},
            )
            return Response({
                "payment": PaymentSerializer(payment).data,
                "integration_status": "manual_review_required",
                "detail": "The provider request could not be confirmed. Automatic retry is blocked to prevent duplicate collection.",
            }, status=503)

    @action(detail=True, methods=["post"], url_path="refresh-status")
    @transaction.atomic
    def refresh_status(self, request, pk=None):
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)

        payment = Payment.objects.select_for_update().select_related("order").filter(
            user=request.user
        ).filter(pk=pk).first()
        if payment is None:
            return Response({"detail": "Payment not found."}, status=404)
        if payment.status in {Payment.Status.SUCCEEDED, Payment.Status.FAILED, Payment.Status.REFUNDED}:
            return Response(PaymentSerializer(payment).data)
        if payment.provider not in {"mtn_momo", "card"} or not payment.reference:
            return Response({
                "payment": PaymentSerializer(payment).data,
                "detail": "Provider status refresh is not configured for this provider.",
            }, status=400)

        try:
            result = get_payment_provider(payment.provider).status(payment.reference)
            provider_data = result.get("provider_response") or {}
            provider_status = str(result.get("provider_status") or "").upper()
            if payment.status == Payment.Status.CREATED and provider_status:
                previous_status = payment.status
                payment.status = Payment.Status.PENDING
                recovered_reference = str(result.get("reference") or "")
                if payment.provider == "card" and recovered_reference.startswith("pi_"):
                    payment.reference = recovered_reference
                safe_metadata = {
                    "external_id": (payment.metadata or {}).get("external_id", ""),
                }
                recovered_client_secret = str(result.get("client_secret") or "")
                if payment.provider == "card" and recovered_client_secret:
                    safe_metadata["client_secret"] = recovered_client_secret
                payment.metadata = safe_metadata
                payment.save(update_fields=["status", "reference", "metadata", "updated_at"])
                PaymentEvent.objects.create(
                    payment=payment,
                    event_type=PaymentEvent.EventType.INITIALIZED,
                    previous_status=previous_status,
                    current_status=Payment.Status.PENDING,
                    provider_reference=payment.reference,
                    note="An uncertain provider request was recovered through a server-side status lookup.",
                    safe_metadata={"verification_result": "provider_reference_recovered"},
                )
            if provider_status in {"SUCCESSFUL", "SUCCEEDED"}:
                expected_external_id = (payment.metadata or {}).get("external_id")
                try:
                    confirmed_amount = Decimal(str(provider_data.get("amount")))
                    if not confirmed_amount.is_finite():
                        raise InvalidOperation
                except (InvalidOperation, TypeError, ValueError):
                    return Response({"detail": "Provider response is missing a valid amount; payment remains pending."}, status=409)
                if (
                    not expected_external_id
                    or str(provider_data.get("externalId", "")) != str(expected_external_id)
                    or confirmed_amount != payment.amount
                    or str(provider_data.get("currency", "")).upper() != payment.currency.upper()
                ):
                    PaymentEvent.objects.create(
                        payment=payment,
                        event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
                        previous_status=payment.status,
                        current_status=payment.status,
                        provider_reference=payment.reference,
                        note="Provider transaction did not match the expected payment; status unchanged.",
                        safe_metadata={"verification_result": "mismatch"},
                    )
                    return Response({
                        "detail": "Provider transaction details do not match this order. Payment remains pending for manual review."
                    }, status=409)

                order = Order.objects.select_for_update().get(pk=payment.order_id)
                if order.status not in {Order.Status.PENDING, Order.Status.PAID}:
                    PaymentEvent.objects.create(
                        payment=payment,
                        event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
                        previous_status=payment.status,
                        current_status=payment.status,
                        provider_reference=payment.reference,
                        note="Provider reported success after the order left a payable state; payment status unchanged.",
                        safe_metadata={"provider_status": "SUCCESSFUL", "verification_result": "order_not_payable"},
                    )
                    return Response({
                        "detail": "The order is no longer payable. Payment remains pending for manual review."
                    }, status=409)

                from .services import confirm_verified_order_payment
                payment = confirm_verified_order_payment(
                    payment=payment,
                    order=order,
                    actor=request.user,
                    provider_result=result,
                )
            elif payment.provider == "card":
                recovered_reference = str(result.get("reference") or "")
                client_secret = str(result.get("client_secret") or "")
                if recovered_reference.startswith("pi_"):
                    payment.reference = recovered_reference
                    safe_metadata = {
                        "external_id": (payment.metadata or {}).get("external_id", ""),
                    }
                    if client_secret:
                        safe_metadata["client_secret"] = client_secret
                    payment.metadata = safe_metadata
                    payment.save(update_fields=["reference", "metadata", "updated_at"])
            elif provider_status in {"FAILED", "REJECTED", "CANCELED", "CANCELLED"}:
                payment.status = Payment.Status.FAILED
                payment.metadata = {
                    "external_id": (payment.metadata or {}).get("external_id", ""),
                    "verified_provider_status": {"status": provider_status},
                }
                payment.save(update_fields=["status", "metadata", "updated_at"])
                PaymentEvent.objects.create(
                    payment=payment,
                    event_type=PaymentEvent.EventType.FAILED,
                    previous_status=Payment.Status.PENDING,
                    current_status=payment.status,
                    provider_reference=payment.reference,
                    note="Provider returned a terminal failed or rejected status.",
                    safe_metadata={"provider_status": provider_status},
                )
            return Response(PaymentSerializer(payment).data)
        except ProviderError as exc:
            return Response({"detail": "Payment provider status could not be verified. Payment state was not changed."}, status=503)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@transaction.atomic
def provider_webhook(request, provider):
    """Verify Stripe signatures and reconcile signed PaymentIntent success events.

    MTN and Airtel callbacks remain disabled until their provider-specific
    authentication and replay-protection contracts are implemented.
    """
    supported = {"mtn_momo", "airtel_money", "stripe", "card"}
    if provider not in supported:
        return Response({"detail": "Unsupported provider."}, status=status.HTTP_404_NOT_FOUND)
    if provider not in {"stripe", "card"}:
        return Response(
            {"received": False, "detail": "Provider callback authentication is not configured; payment state was not changed."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    import os
    webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    signature = request.headers.get("Stripe-Signature", "")
    if not webhook_secret or not signature:
        return Response(
            {"received": False, "detail": "Stripe webhook verification is not configured; payment state was not changed."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    payload = request.body
    if len(payload) > 1_048_576:
        return Response({"detail": "Webhook payload exceeds the allowed size."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

    try:
        import stripe
    except ImportError:
        return Response({"detail": "Stripe verification dependency is unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    try:
        event = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=signature,
            secret=webhook_secret,
            tolerance=300,
        )
    except Exception:
        # Do not expose signature, payload or provider verification internals.
        return Response({"detail": "Stripe webhook signature or payload is invalid."}, status=status.HTTP_400_BAD_REQUEST)

    event_data = event.to_dict_recursive() if hasattr(event, "to_dict_recursive") else event
    if not isinstance(event_data, dict):
        return Response({"detail": "Stripe webhook event is malformed."}, status=status.HTTP_400_BAD_REQUEST)
    stripe_secret_key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not (stripe_secret_key.startswith("sk_test_") or stripe_secret_key.startswith("sk_live_")):
        return Response(
            {"detail": "Stripe API environment is not configured for webhook verification."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    expected_live_mode = stripe_secret_key.startswith("sk_live_")
    event_live_mode = event_data.get("livemode")
    if not isinstance(event_live_mode, bool) or event_live_mode != expected_live_mode:
        return Response(
            {"detail": "Stripe event mode does not match the configured API environment."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    event_id = str(event_data.get("id") or "")
    event_type = str(event_data.get("type") or "")
    intent = ((event_data.get("data") or {}).get("object") or {})
    if not event_id or not isinstance(intent, dict):
        return Response({"detail": "Stripe webhook event is incomplete."}, status=status.HTTP_400_BAD_REQUEST)

    # Non-success events cannot make an order paid. The buyer can refresh the
    # intent status or retry an eligible payment using the existing flow.
    if event_type != "payment_intent.succeeded":
        return Response({"received": True, "processed": False, "reason": "event_type_not_actionable"})

    intent_id = str(intent.get("id") or "")
    if not intent_id or str(intent.get("status") or "").lower() != "succeeded":
        return Response({"detail": "Stripe success event does not contain a succeeded PaymentIntent."}, status=status.HTTP_400_BAD_REQUEST)

    metadata = intent.get("metadata") or {}
    actual_external_id = metadata.get("enock_reference") if isinstance(metadata, dict) else None
    payment = Payment.objects.select_for_update().select_related("order", "user").filter(
        provider="card", reference=intent_id
    ).first()
    if payment is None and actual_external_id:
        candidates = list(
            Payment.objects.select_for_update().select_related("order", "user").filter(
                provider="card", metadata__external_id=str(actual_external_id)
            )[:2]
        )
        if len(candidates) == 1:
            payment = candidates[0]
            if payment.status in {Payment.Status.CREATED, Payment.Status.PENDING}:
                previous_status = payment.status
                payment.reference = intent_id
                payment.status = Payment.Status.PENDING
                payment.metadata = {"external_id": str(actual_external_id)}
                payment.save(update_fields=["reference", "status", "metadata", "updated_at"])
                PaymentEvent.objects.create(
                    payment=payment,
                    event_type=PaymentEvent.EventType.INITIALIZED,
                    previous_status=previous_status,
                    current_status=Payment.Status.PENDING,
                    provider_reference=intent_id,
                    note="Signed Stripe event recovered the provider reference after an uncertain intent-creation response.",
                    safe_metadata={"verification_result": "provider_reference_recovered"},
                )
    if payment is None:
        # A valid event for another Stripe account/application is acknowledged
        # without disclosing whether a local order exists.
        return Response({"received": True, "processed": False, "reason": "unmatched_payment"})
    if payment.status == Payment.Status.SUCCEEDED:
        return Response({"received": True, "processed": True, "duplicate": True})
    if payment.status != Payment.Status.PENDING:
        return Response({"received": True, "processed": False, "reason": "payment_not_pending"})

    expected_external_id = (payment.metadata or {}).get("external_id")
    currency = str(intent.get("currency") or "").upper()
    try:
        from .providers import _stripe_major_units
        confirmed_amount = Decimal(_stripe_major_units(intent.get("amount"), currency))
        if not confirmed_amount.is_finite():
            raise InvalidOperation
    except (InvalidOperation, TypeError, ValueError, ArithmeticError):
        confirmed_amount = None

    if (
        not expected_external_id
        or str(actual_external_id or "") != str(expected_external_id)
        or confirmed_amount != payment.amount
        or currency != payment.currency.upper()
    ):
        PaymentEvent.objects.create(
            payment=payment,
            event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
            previous_status=payment.status,
            current_status=payment.status,
            provider_reference=event_id[:160],
            note="Signed Stripe event did not match the stored payment reference, amount or currency.",
            safe_metadata={"verification_result": "mismatch"},
        )
        return Response({"received": True, "processed": False, "reason": "payment_mismatch"})

    order = Order.objects.select_for_update().get(pk=payment.order_id)
    if order.status not in {Order.Status.PENDING, Order.Status.PAID}:
        PaymentEvent.objects.create(
            payment=payment,
            event_type=PaymentEvent.EventType.VERIFICATION_MISMATCH,
            previous_status=payment.status,
            current_status=payment.status,
            provider_reference=event_id[:160],
            note="Signed Stripe success arrived after the order left a payable state.",
            safe_metadata={"verification_result": "order_not_payable"},
        )
        return Response({"received": True, "processed": False, "reason": "order_not_payable"})

    from .services import confirm_verified_order_payment
    try:
        confirm_verified_order_payment(
            payment=payment,
            order=order,
            actor=payment.user,
            provider_result={"provider_status": "SUCCEEDED"},
        )
    except DjangoValidationError:
        return Response({"received": True, "processed": False, "reason": "confirmation_requires_review"})
    return Response({"received": True, "processed": True})
