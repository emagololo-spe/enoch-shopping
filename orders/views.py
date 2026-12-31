from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from catalog.models import Product, StockMovement
from payments.models import Payment
from shipping.models import Shipment, ShipmentEvent, SellerItemFulfilment, SellerItemFulfilmentEvent, DeliveryQuote, OrderDeliveryLeg
from commissions.models import RefundAdjustment
from group_finance.permissions import ETGFinanceSupervisorPermission
from users.access_control import has_division_access
from .models import Order, OrderItem, RefundRequest, RefundRequestEvent, RefundDispute, RefundDisputeEvent, OrderTaxSnapshot, StockReservation
from .serializers import OrderSerializer, RefundRequestSerializer
from .stock import cancel_pending_order


def refundable_amount(order_item):
    gross = order_item.unit_price * order_item.quantity
    confirmed = RefundAdjustment.objects.filter(
        commission_entry__order_item=order_item
    ).aggregate(total=Sum("refunded_gross_amount"))["total"] or Decimal("0.00")
    reserved = RefundRequest.objects.filter(
        order_item=order_item,
        status__in=[RefundRequest.Status.PENDING, RefundRequest.Status.APPROVED],
    ).aggregate(total=Sum("requested_amount"))["total"] or Decimal("0.00")
    return gross - confirmed - reserved


def order_is_refundable(order):
    if order.payment_method == "cash_on_delivery":
        return order.status == Order.Status.DELIVERED
    return (
        order.status in {
            Order.Status.PAID, Order.Status.PROCESSING,
            Order.Status.SHIPPED, Order.Status.DELIVERED,
        }
        and Payment.objects.filter(order=order, status=Payment.Status.SUCCEEDED).exists()
    )


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).select_related("shipment").prefetch_related("items", "shipment__events").order_by("-created_at")

    @action(detail=True, methods=["post"], url_path="cancel")
    @transaction.atomic
    def cancel(self, request, pk=None):
        order = self.get_object()
        try:
            cancel_pending_order(order.pk)
        except ValueError:
            return Response({"detail": "Order cannot be cancelled in its current state."}, status=status.HTTP_409_CONFLICT)
        order.refresh_from_db()
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="checkout")
    @transaction.atomic
    def checkout(self, request):
        items = request.data.get("items")
        address = (request.data.get("shipping_address") or "").strip()
        country = (request.data.get("shipping_country") or "").strip()
        payment_method = (request.data.get("payment_method") or "cash_on_delivery").strip().lower()
        notes = (request.data.get("notes") or "").strip()

        if not isinstance(items, list) or not items:
            return Response({"detail": "Your cart must contain at least one item."}, status=400)
        if not address or not country:
            return Response({"detail": "Shipping address and country are required."}, status=400)
        if payment_method not in {"cash_on_delivery", "mtn_momo", "airtel_money", "card"}:
            return Response({"detail": "Unsupported payment method."}, status=400)

        currency = None
        subtotal = Decimal("0.00")
        prepared = []
        # Combine duplicate cart lines before checking inventory. Otherwise two
        # separate lines can each pass against the same unchanged stock balance.
        quantities_by_product = {}
        for raw in items:
            if not isinstance(raw, dict):
                return Response({"detail": "Each cart item must be an object."}, status=400)
            try:
                product_id, quantity = int(raw.get("product_id")), int(raw.get("quantity", 1))
            except (TypeError, ValueError):
                return Response({"detail": "Invalid cart item."}, status=400)
            if product_id < 1 or quantity < 1:
                return Response({"detail": "Product IDs and quantities must be positive integers."}, status=400)
            quantities_by_product[product_id] = quantities_by_product.get(product_id, 0) + quantity

        # Lock product rows in ascending primary-key order to reduce deadlock
        # risk when concurrent carts contain overlapping products in different
        # client-supplied orders.
        for product_id in sorted(quantities_by_product):
            try:
                product = Product.objects.select_for_update().select_related("seller").get(
                    pk=product_id, status=Product.Status.ACTIVE
                )
            except Product.DoesNotExist:
                return Response({"detail": f"Product {product_id} is unavailable."}, status=400)
            quantity = quantities_by_product[product_id]
            if product.stock_quantity < quantity:
                return Response({"detail": f"Not enough stock for {product.name}. Available: {product.stock_quantity}."}, status=400)
            if currency and product.currency != currency:
                return Response({"detail": "All checkout items must use the same currency."}, status=400)
            currency = product.currency
            subtotal += product.price * quantity
            prepared.append((product, quantity))

        # Each marketplace seller needs exactly one accepted delivery price.
        # GPS road-route quotes and accepted manual assessments may be mixed
        # across sellers, but all delivery legs must use the same destination.
        seller_ids = {product.seller_id for product, _quantity in prepared if product.seller_id}
        raw_quote_references = request.data.get("delivery_quote_references", [])
        raw_manual_ids = request.data.get("manual_delivery_assessment_ids", [])
        if not isinstance(raw_quote_references, list) or not isinstance(raw_manual_ids, list):
            return Response({"detail": "Delivery quote references and manual assessment IDs must be lists."}, status=400)
        if len(raw_quote_references) + len(raw_manual_ids) != len(seller_ids):
            if seller_ids:
                return Response({"detail": "Provide exactly one valid delivery quote or accepted manual assessment for each marketplace seller."}, status=400)
            if raw_quote_references or raw_manual_ids:
                return Response({"detail": "This platform-owned order does not require seller delivery assessments."}, status=400)

        delivery_quotes = []
        manual_assessments = []
        quote_seller_ids = set()
        manual_seller_ids = set()
        if raw_quote_references:
            try:
                from uuid import UUID
                quote_references = [UUID(str(value)) for value in raw_quote_references]
            except (TypeError, ValueError, AttributeError):
                return Response({"detail": "One or more delivery quote references are invalid."}, status=400)
            if len(set(quote_references)) != len(quote_references):
                return Response({"detail": "Duplicate delivery quote references are not allowed."}, status=400)
            delivery_quotes = list(
                DeliveryQuote.objects.select_for_update().filter(
                    reference__in=quote_references, customer=request.user,
                    expires_at__gt=timezone.now(), currency=currency,
                ).select_related("seller", "delivery_location")
            )
            if len(delivery_quotes) != len(quote_references):
                return Response({"detail": "A delivery quote is missing, expired, already used, or belongs to another customer/currency."}, status=400)
            quotes_by_seller = {quote.seller_id: quote for quote in delivery_quotes}
            if len(quotes_by_seller) != len(delivery_quotes):
                return Response({"detail": "Only one delivery quote is allowed per seller."}, status=400)
            quote_seller_ids = set(quotes_by_seller)
            for quote in delivery_quotes:
                seller, location = quote.seller, quote.delivery_location
                if (
                    seller.status != "verified" or not seller.store_location_verified
                    or seller.store_latitude != quote.origin_latitude
                    or seller.store_longitude != quote.origin_longitude
                    or not location.gps_consent
                    or location.latitude != quote.destination_latitude
                    or location.longitude != quote.destination_longitude
                    or location.address.strip().casefold() != address.casefold()
                ):
                    return Response({"detail": "A seller or delivery location changed after quotation. Please request fresh delivery quotes."}, status=400)

        if raw_manual_ids:
            try:
                manual_ids = [int(value) for value in raw_manual_ids]
            except (TypeError, ValueError):
                return Response({"detail": "Manual delivery assessment IDs must be integers."}, status=400)
            if len(set(manual_ids)) != len(manual_ids):
                return Response({"detail": "Duplicate manual delivery assessments are not allowed."}, status=400)
            from shipping.models import ManualDeliveryAssessment
            manual_assessments = list(
                ManualDeliveryAssessment.objects.select_for_update().filter(
                    pk__in=manual_ids, customer=request.user,
                    status=ManualDeliveryAssessment.Status.APPROVED,
                    accepted_at__isnull=False, expires_at__gt=timezone.now(),
                    currency_snapshot=currency, order_delivery_leg__isnull=True,
                ).select_related("seller", "delivery_location", "tariff")
            )
            if len(manual_assessments) != len(manual_ids):
                return Response({"detail": "A manual assessment is missing, expired, unaccepted, or belongs to another customer/currency."}, status=400)
            assessments_by_seller = {item.seller_id: item for item in manual_assessments}
            if len(assessments_by_seller) != len(manual_assessments):
                return Response({"detail": "Only one manual assessment is allowed per seller."}, status=400)
            manual_seller_ids = set(assessments_by_seller)
            for item in manual_assessments:
                if (
                    item.delivery_location.latitude is not None
                    or item.delivery_location.longitude is not None
                    or item.address_snapshot.strip().casefold() != address.casefold()
                    or item.delivery_location.address.strip().casefold() != item.address_snapshot.strip().casefold()
                    or item.fee_snapshot is None or item.tariff_id is None
                    or not item.tariff.active
                    or item.tariff.effective_from > timezone.localdate()
                    or (item.tariff.effective_until and item.tariff.effective_until < timezone.localdate())
                    or item.tariff.currency != item.currency_snapshot
                    or item.tariff.manual_address_fee != item.fee_snapshot
                ):
                    return Response({"detail": "A manual assessment no longer matches its approved address or owner tariff. Request a fresh assessment."}, status=400)

        if quote_seller_ids & manual_seller_ids:
            return Response({"detail": "A seller cannot have both a GPS quote and a manual assessment in the same order."}, status=400)
        if quote_seller_ids | manual_seller_ids != seller_ids:
            return Response({"detail": "Provide exactly one valid delivery price for every marketplace seller in this order."}, status=400)
        all_delivery_locations = (
            {quote.delivery_location_id for quote in delivery_quotes}
            | {item.delivery_location_id for item in manual_assessments}
        )
        if len(all_delivery_locations) > 1:
            # Different saved location records are allowed only if their written
            # destination is identical, as long as the customer has chosen one
            # common address in the checkout request.
            all_addresses = {
                quote.delivery_location.address.strip().casefold() for quote in delivery_quotes
            } | {
                item.delivery_location.address.strip().casefold() for item in manual_assessments
            }
            if len(all_addresses) != 1 or all_addresses != {address.casefold()}:
                return Response({"detail": "All seller delivery methods must use the same customer delivery address."}, status=400)

        shipping_fee = (
            sum((quote.fee for quote in delivery_quotes), Decimal("0.00"))
            + sum((item.fee_snapshot for item in manual_assessments), Decimal("0.00"))
        )
        tax = Decimal("0.00")
        order = Order.objects.create(
            user=request.user, currency=currency or "UGX", subtotal=subtotal,
            shipping_fee=shipping_fee, tax=tax, total=subtotal + shipping_fee + tax,
            shipping_address=address, shipping_country=country,
            payment_method=payment_method, notes=notes,
        )
        for quote in delivery_quotes:
            OrderDeliveryLeg.objects.create(
                order=order, seller=quote.seller, quote=quote,
                currency=quote.currency, distance_km=quote.distance_km, fee=quote.fee,
            )
        for assessment in manual_assessments:
            OrderDeliveryLeg.objects.create(
                order=order, seller=assessment.seller, manual_assessment=assessment,
                currency=assessment.currency_snapshot, distance_km=None,
                fee=assessment.fee_snapshot,
            )
        OrderTaxSnapshot.objects.create(
            order=order,
            jurisdiction_country=country,
            currency=order.currency,
            taxable_subtotal=order.subtotal,
            taxable_shipping=order.shipping_fee,
            tax_amount=order.tax,
            status=OrderTaxSnapshot.Status.NOT_CONFIGURED,
            assessment_note=(
                "Tax was not calculated or collected. Checkout does not yet have "
                "a verified jurisdiction mapping and approved applicable tax rule."
            ),
        )
        reservation_expiry = (
            timezone.now() + timedelta(minutes=30)
            if payment_method in {"mtn_momo", "airtel_money", "card"}
            else None
        )
        for product, quantity in prepared:
            order_item = OrderItem.objects.create(
                order=order, product=product, product_name=product.name,
                seller_name=product.seller.store_name if product.seller_id else "Enock Shopping Center",
                unit_price=product.price, quantity=quantity,
            )
            StockReservation.objects.create(
                order_item=order_item,
                quantity=quantity,
                expires_at=reservation_expiry,
            )
            if product.seller_id:
                seller_fulfilment = SellerItemFulfilment.objects.create(
                    order_item=order_item, seller=product.seller,
                    status=SellerItemFulfilment.Status.PENDING,
                )
                SellerItemFulfilmentEvent.objects.create(
                    fulfilment=seller_fulfilment, previous_status="",
                    new_status=SellerItemFulfilment.Status.PENDING,
                    actor=request.user,
                    note="Seller fulfilment task created at checkout.",
                )
            if product.seller_id:
                from notifications.services import create_notification
                payment_message = (
                    "A cash-on-delivery order item is ready for your preparation workflow."
                    if payment_method == "cash_on_delivery"
                    else "An order item has been reserved. Preparation unlocks after verified payment."
                )
                create_notification(
                    product.seller.user,
                    "New order item assigned",
                    f"{product.name} · Order #{order.pk} · Quantity {quantity}. {payment_message}",
                    notification_type="order",
                    related_id=seller_fulfilment.pk,
                    related_type="seller_item_fulfilment",
                )
            before_available = product.stock_quantity
            product.stock_quantity -= quantity
            product.save(update_fields=["stock_quantity", "updated_at"])
            StockMovement.objects.create(
                product=product, actor=request.user,
                quantity_delta=-quantity,
                quantity_before=before_available,
                quantity_after=product.stock_quantity,
                reason=f"Checkout stock reservation for order #{order.pk}.",
                movement_type=StockMovement.MovementType.ORDER_RESERVED,
                source_reference=f"order_item:{order_item.pk}",
            )
        shipment = Shipment.objects.create(
            order=order, carrier="Local Courier", status=Shipment.Status.PENDING,
            destination_address=address,
        )
        ShipmentEvent.objects.create(
            shipment=shipment, event_type=ShipmentEvent.EventType.CREATED,
            title="Order placed",
            description="Your order has been created and is waiting for pickup.",
            location=country,
        )
        return Response(OrderSerializer(order).data, status=201)


class RefundRequestViewSet(viewsets.ModelViewSet):
    serializer_class = RefundRequestSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = RefundRequest.objects.select_related(
            "order_item", "order_item__order", "customer", "reviewed_by"
        ).prefetch_related("events", "dispute__events")
        if has_division_access(self.request.user, "finance", "viewer"):
            pass
        else:
            queryset = queryset.filter(customer=self.request.user)

        # Order detail pages request only the refund history for that order.
        # Ownership filtering is applied first, so a supplied order ID never
        # grants access to another customer's refund records.
        order_id = self.request.query_params.get("order_id")
        if order_id is not None:
            try:
                order_id = int(order_id)
            except (TypeError, ValueError):
                return queryset.none()
            if order_id < 1:
                return queryset.none()
            queryset = queryset.filter(order_item__order_id=order_id)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        item_id = serializer.validated_data["order_item"].pk
        item = OrderItem.objects.select_for_update().select_related("order").get(pk=item_id)
        if item.order.user_id != self.request.user.pk:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You can request a refund only for your own order.")
        return_request = serializer.validated_data.get("return_request")
        if return_request is not None:
            from shipping.models import ReturnRequest
            return_request = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
            if return_request.user_id != self.request.user.pk:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied("You can link only your own return request.")
            if return_request.order_item_id != item.pk or return_request.order_id != item.order_id:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"return_request": "The return request must belong to this exact order item."})
            if return_request.status != ReturnRequest.Status.RECEIVED:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"return_request": "The returned item must be received and inspected before linking a refund request."})
        if not order_is_refundable(item.order):
            from rest_framework.exceptions import ValidationError
            raise ValidationError("The order must be paid, or a cash-on-delivery order delivered, before a refund can be requested.")
        amount = serializer.validated_data["requested_amount"]
        if amount > refundable_amount(item):
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"requested_amount": "This amount exceeds the remaining refundable value for this item."})
        refund = serializer.save(customer=self.request.user)
        RefundRequestEvent.objects.create(
            refund_request=refund, from_status="",
            to_status=RefundRequest.Status.PENDING, action="customer_submitted",
            actor=self.request.user, note="Customer submitted a refund request.",
        )

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[ETGFinanceSupervisorPermission],
    )
    @transaction.atomic
    def review(self, request, pk=None):
        refund = RefundRequest.objects.select_for_update().select_related(
            "order_item", "order_item__order"
        ).get(pk=pk)
        raw_decision = request.data.get("decision", "")
        raw_note = request.data.get("review_note", "")
        if not isinstance(raw_decision, str) or not isinstance(raw_note, str):
            return Response({"detail": "decision and review_note must be plain text."}, status=400)
        decision = raw_decision.strip().lower()
        note = raw_note.strip()
        if decision not in {"approve", "reject"}:
            return Response({"detail": "decision must be approve or reject."}, status=400)
        if len(note) < 5:
            return Response({"detail": "A customer-visible review note of at least five characters is required."}, status=400)
        if len(note) > 1000:
            return Response({"detail": "Review note cannot exceed 1,000 characters."}, status=400)
        if refund.status != RefundRequest.Status.PENDING:
            return Response({"detail": "Only pending requests can be reviewed."}, status=409)
        previous_status = refund.status
        item = OrderItem.objects.select_for_update().select_related("order").get(pk=refund.order_item_id)
        if decision == "approve":
            if not order_is_refundable(item.order):
                return Response({"detail": "The order is no longer eligible for refund review."}, status=409)
            if refund.requested_amount > refundable_amount(item) + refund.requested_amount:
                return Response({"detail": "The remaining refundable value has changed; review requires finance reconciliation."}, status=409)
            refund.status = RefundRequest.Status.APPROVED
        else:
            refund.status = RefundRequest.Status.REJECTED
        refund.review_note = note
        refund.reviewed_by = request.user
        refund.reviewed_at = timezone.now()
        refund.save(update_fields=["status", "review_note", "reviewed_by", "reviewed_at", "updated_at"])
        RefundRequestEvent.objects.create(
            refund_request=refund, from_status=previous_status,
            to_status=refund.status, action="staff_review",
            actor=request.user, note=note,
        )
        from notifications.services import create_notification
        if refund.status == RefundRequest.Status.APPROVED:
            notification_title = "Your refund request was approved"
            notification_message = f"Your refund request for order item #{refund.order_item_id} was approved and is awaiting provider refund. Finance note: {note}"
        else:
            notification_title = "Your refund request was declined"
            notification_message = f"Your refund request for order item #{refund.order_item_id} was declined. Finance note: {note}"
        create_notification(
            refund.customer,
            notification_title,
            notification_message[:2000],
            notification_type="order",
            related_id=refund.pk,
            related_type="refund_request",
        )
        return Response(self.get_serializer(refund).data)

    @action(detail=True, methods=["post"], url_path="dispute", url_name="dispute")
    @transaction.atomic
    def dispute_decision(self, request, pk=None):
        refund = self.get_object()
        refund = RefundRequest.objects.select_for_update().get(pk=refund.pk)
        if refund.customer_id != request.user.pk:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only the customer who requested this refund can dispute its decision.")
        if refund.status not in {RefundRequest.Status.APPROVED, RefundRequest.Status.REJECTED}:
            return Response(
                {"detail": "A dispute can be opened only after Finance has approved or rejected the refund request."},
                status=409,
            )
        if hasattr(refund, "dispute"):
            return Response({"detail": "A dispute has already been opened for this refund request."}, status=409)
        raw_reason = request.data.get("reason", "")
        if not isinstance(raw_reason, str):
            return Response({"detail": "Dispute reason must be plain text."}, status=400)
        reason = raw_reason.strip()
        if len(reason) < 5 or len(reason) > 1000:
            return Response({"detail": "Dispute reason must contain 5–1,000 characters."}, status=400)
        from datetime import timedelta
        dispute = RefundDispute.objects.create(
            refund_request=refund, customer=request.user, reason=reason,
            response_due_at=timezone.now() + timedelta(hours=72),
        )
        RefundDisputeEvent.objects.create(
            dispute=dispute, from_status="", to_status=RefundDispute.Status.SUBMITTED,
            action="customer_disputed", actor=request.user, note=reason,
        )
        if refund.reviewed_by_id:
            from notifications.services import create_notification
            create_notification(
                refund.reviewed_by,
                "Refund decision disputed",
                f"Customer opened a dispute for refund request #{refund.pk}. An independent Finance supervisor review is required.",
                notification_type="order", related_id=refund.pk, related_type="refund_dispute",
            )
        return Response(self.get_serializer(refund).data, status=201)

    @action(
        detail=True, methods=["post"], url_path="resolve-dispute",
        permission_classes=[ETGFinanceSupervisorPermission],
    )
    @transaction.atomic
    def resolve_dispute(self, request, pk=None):
        refund = RefundRequest.objects.select_for_update().select_related(
            "order_item", "order_item__order", "reviewed_by", "customer"
        ).get(pk=pk)
        try:
            dispute = RefundDispute.objects.select_for_update().get(refund_request=refund)
        except RefundDispute.DoesNotExist:
            return Response({"detail": "No customer dispute exists for this refund request."}, status=404)
        if dispute.status != RefundDispute.Status.SUBMITTED:
            return Response({"detail": "This dispute has already been resolved."}, status=409)
        if dispute.customer_id != refund.customer_id:
            return Response({"detail": "Dispute ownership does not match the refund customer."}, status=409)
        if refund.reviewed_by_id == request.user.pk:
            return Response(
                {"detail": "The original refund decision-maker cannot resolve the customer's dispute."},
                status=403,
            )
        raw_outcome = request.data.get("outcome", "")
        raw_note = request.data.get("resolution_note", "")
        if not isinstance(raw_outcome, str) or not isinstance(raw_note, str):
            return Response({"detail": "outcome and resolution_note must be plain text."}, status=400)
        outcome = raw_outcome.strip().lower()
        note = raw_note.strip()
        if outcome not in {RefundDispute.Status.CUSTOMER_UPHELD, RefundDispute.Status.FINANCE_UPHELD}:
            return Response({"detail": "outcome must be customer_upheld or finance_upheld."}, status=400)
        if len(note) < 5 or len(note) > 1000:
            return Response({"detail": "Resolution note must contain 5–1,000 characters."}, status=400)

        previous_dispute_status = dispute.status
        if outcome == RefundDispute.Status.CUSTOMER_UPHELD and refund.status == RefundRequest.Status.REJECTED:
            item = OrderItem.objects.select_for_update().select_related("order").get(pk=refund.order_item_id)
            if not order_is_refundable(item.order):
                return Response({"detail": "The order is no longer eligible for refund approval."}, status=409)
            if refund.requested_amount > refundable_amount(item):
                return Response({"detail": "The remaining refundable amount has changed; Finance reconciliation is required."}, status=409)
            previous_refund_status = refund.status
            refund.status = RefundRequest.Status.APPROVED
            # Preserve the original Finance decision-maker and original note.
            # The independent outcome is recorded on the dispute and its event.
            refund.save(update_fields=["status", "updated_at"])
            RefundRequestEvent.objects.create(
                refund_request=refund, from_status=previous_refund_status,
                to_status=RefundRequest.Status.APPROVED, action="independent_dispute_resolution",
                actor=request.user, note=note,
            )

        dispute.status = outcome
        dispute.resolution_note = note
        dispute.resolved_by = request.user
        dispute.resolved_at = timezone.now()
        dispute.save(update_fields=["status", "resolution_note", "resolved_by", "resolved_at", "updated_at"])
        RefundDisputeEvent.objects.create(
            dispute=dispute, from_status=previous_dispute_status, to_status=outcome,
            action="independent_finance_resolution", actor=request.user, note=note,
        )
        from notifications.services import create_notification
        create_notification(
            refund.customer,
            "Your refund dispute has been resolved",
            f"Independent Finance review outcome: {outcome.replace('_', ' ')}. {note}",
            notification_type="order", related_id=refund.pk, related_type="refund_dispute",
        )
        return Response(self.get_serializer(refund).data)
