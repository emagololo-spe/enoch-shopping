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
        order_id = request.data.get("order_id")
        provider_name = str(request.data.get("provider") or "card").strip().lower()
        phone = str(request.data.get("phone") or getattr(request.user, "phone", "") or "").strip()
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
            payment.metadata = {
                **(payment.metadata or {}),
                **result,
                "external_id": (payment.metadata or {}).get("external_id", payment.reference),
            }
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
        payment = Payment.objects.select_for_update().select_related("order").filter(
            user=request.user
        ).filter(pk=pk).first()
        if payment is None:
            return Response({"detail": "Payment not found."}, status=404)
        if payment.status in {Payment.Status.SUCCEEDED, Payment.Status.FAILED, Payment.Status.REFUNDED}:
            return Response(PaymentSerializer(payment).data)
        if payment.provider != "mtn_momo" or not payment.reference:
            return Response({
                "payment": PaymentSerializer(payment).data,
                "detail": "Provider status refresh is not configured for this provider.",
            }, status=400)

        try:
            result = get_payment_provider(payment.provider).status(payment.reference)
            provider_data = result.get("provider_response") or {}
            provider_status = str(result.get("provider_status") or "").upper()
            if provider_status == "SUCCESSFUL":
                expected_external_id = (payment.metadata or {}).get("external_id")
                try:
                    confirmed_amount = Decimal(str(provider_data.get("amount")))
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

                payment.status = Payment.Status.SUCCEEDED
                payment.metadata = {**(payment.metadata or {}), "verified_provider_status": result}
                payment.save(update_fields=["status", "metadata", "updated_at"])
                PaymentEvent.objects.create(
                    payment=payment,
                    event_type=PaymentEvent.EventType.SUCCEEDED,
                    previous_status=Payment.Status.PENDING,
                    current_status=payment.status,
                    provider_reference=payment.reference,
                    note="Provider status, amount, currency and external reference matched.",
                    safe_metadata={"provider_status": "SUCCESSFUL", "verification_result": "matched"},
                )
                if order.status == Order.Status.PENDING:
                    order.status = Order.Status.PAID
                    order.save(update_fields=["status", "updated_at"])
                from orders.stock import consume_order_reservations
                consume_order_reservations(order)
                from commissions.services import record_order_commissions
                record_order_commissions(
                    order=order,
                    eligibility_event="payment_confirmed",
                    actor=request.user,
                )
                # Delivery income is recognised separately from product sales
                # only after authenticated provider confirmation. A missing
                # Finance map must not undo a real provider-confirmed payment.
                if order.delivery_legs.exists():
                    from group_finance.services import post_marketplace_delivery_fee_entry
                    from group_finance.models import FinanceAuditEvent
                    try:
                        post_marketplace_delivery_fee_entry(order, request.user)
                    except DjangoValidationError as exc:
                        FinanceAuditEvent.objects.create(
                            entity_type="order",
                            object_id=order.pk,
                            action="delivery_fee_posting_pending",
                            actor=request.user,
                            note="Provider payment was confirmed; delivery-fee ledger recognition requires Finance configuration or review.",
                            metadata={
                                "order_reference": str(order.pk),
                                "currency": order.currency,
                                "delivery_fee": str(order.shipping_fee),
                                "reason": str(exc)[:500],
                            },
                        )
                # Notify each seller only after provider status, amount,
                # currency and external reference have all been verified.
                # Do not expose the buyer's address, phone or delivery data.
                from notifications.services import create_notification
                seller_profiles = (
                    order.items.filter(product__seller__isnull=False)
                    .values_list("product__seller_id", flat=True).distinct()
                )
                from sellers.models import SellerProfile
                for seller in SellerProfile.objects.filter(
                    pk__in=seller_profiles
                ).select_related("user"):
                    item_names = list(
                        order.items.filter(product__seller=seller)
                        .values_list("product_name", flat=True).distinct()
                    )
                    create_notification(
                        seller.user,
                        "Payment confirmed — prepare your order",
                        f"Payment for order #{order.pk} is verified. You may begin preparation for: {', '.join(item_names[:5])}.",
                        notification_type="order",
                        related_id=order.pk,
                        related_type="order",
                    )
            elif provider_status in {"FAILED", "REJECTED"}:
                payment.status = Payment.Status.FAILED
                payment.metadata = {**(payment.metadata or {}), "verified_provider_status": result}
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
