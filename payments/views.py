from decimal import Decimal, InvalidOperation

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
        if payment.status in {Payment.Status.FAILED, Payment.Status.REFUNDED}:
            return Response({
                "detail": "This payment attempt is terminal. Create a separately reviewed payment attempt before collecting again."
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

        if not payment.reference:
            payment.reference = f"ENOCK-{order.pk}-{get_random_string(10).upper()}"
        payment.customer_phone = phone
        payment.metadata = {**(payment.metadata or {}), "external_id": payment.reference}
        payment.save(update_fields=["reference", "customer_phone", "metadata", "updated_at"])

        try:
            if provider_name in {"mtn_momo", "airtel_money"}:
                if not phone:
                    return Response({"detail": "A valid mobile money phone number is required."}, status=400)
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
def provider_webhook(request, provider):
    """Fail closed until official provider-specific authentication is implemented."""
    supported = {"mtn_momo", "airtel_money", "stripe", "card"}
    if provider not in supported:
        return Response({"detail": "Unsupported provider."}, status=status.HTTP_404_NOT_FOUND)
    return Response(
        {
            "received": False,
            "detail": (
                "Webhook signature verification is not configured. "
                "Payment status was not changed."
            ),
        },
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )
