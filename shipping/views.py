import math
import json
from datetime import datetime, timedelta

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response

from .permissions import (
    ETGLogisticsDispatchPermission,
    ETGLogisticsSupervisorPermission,
    ETGShoppingSupervisorPermission,
    ETGReturnOperationsPermission,
)
from users.access_control import has_division_access

from .models import CustomerDeliveryLocation, ShippingZone, Shipment, ShipmentLocation, ShipmentEvent, ReturnRequest, ReturnRequestEvent, ReturnStockDisposition, ShipmentVerificationChallenge, ShipmentVerificationEvent, DeliveryPartner, FleetDriver, FleetVehicle, ShipmentAssignment, ShipmentAssignmentEvent
from .services import transition_shipment
from .serializers import (
    ShippingZoneSerializer,
    ShipmentSerializer,
    ShipmentLocationSerializer,
    ShipmentEventSerializer,
    ReturnRequestSerializer,
    CustomerDeliveryLocationSerializer,
)




class CustomerDeliveryQuoteCreateView(APIView):
    """Create a short-lived delivery quote from verified server-side location data."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from .distance import DistanceQuoteError
        from .quotes import create_customer_delivery_quote

        seller_id = request.data.get("seller_id")
        location_id = request.data.get("delivery_location_id")
        if seller_id in (None, "") or location_id in (None, ""):
            return Response(
                {"detail": "seller_id and delivery_location_id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            quote = create_customer_delivery_quote(
                customer=request.user,
                seller_id=seller_id,
                delivery_location_id=location_id,
            )
        except DistanceQuoteError as exc:
            return Response(
                {"detail": "A road-delivery route could not be calculated. Verify the address or try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE if exc.unavailable else status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "quote_reference": str(quote.reference),
                "seller_id": quote.seller_id,
                "distance_km": str(quote.distance_km),
                "duration_seconds": quote.duration_seconds,
                "currency": quote.currency,
                "delivery_fee": str(quote.fee),
                "expires_at": quote.expires_at.isoformat(),
                "message": "This is a delivery quote only. It has not been added to an order or charged.",
            },
            status=status.HTTP_201_CREATED,
        )


class CustomerDeliveryLocationViewSet(viewsets.ModelViewSet):
    """Authenticated customers manage only their own saved delivery locations."""
    serializer_class = CustomerDeliveryLocationSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]

    def get_queryset(self):
        return CustomerDeliveryLocation.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ShippingZoneViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    queryset = ShippingZone.objects.filter(active=True).order_by("name", "pk")
    serializer_class = ShippingZoneSerializer


class ShipmentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ShipmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        if getattr(self, "action", None) in {"dispatch_board", "assign_dispatch"}:
            return [ETGLogisticsDispatchPermission()]
        return super().get_permissions()

    def get_queryset(self):
        user = self.request.user
        if user.is_staff and has_division_access(user, "logistics", "viewer"):
            return Shipment.objects.all().order_by("-created_at", "-pk").prefetch_related("locations", "events")
        return Shipment.objects.filter(order__user=user).order_by("-created_at", "-pk").prefetch_related("locations", "events")


    @action(detail=True, methods=["post"], url_path="verification/request")
    @transaction.atomic
    def request_verification(self, request, pk=None):
        """Issue a short-lived customer email OTP for collection or delivery."""
        if not has_division_access(request.user, "logistics", "supervisor"):
            return Response({"detail": "ETG Logistics supervisor access is required."}, status=status.HTTP_403_FORBIDDEN)
        shipment = Shipment.objects.select_for_update().select_related("order__user").filter(pk=pk).first()
        if shipment is None:
            return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
        raw_purpose = request.data.get("purpose", "")
        if not isinstance(raw_purpose, str):
            return Response({"detail": "purpose must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        purpose = raw_purpose.strip().lower()
        if purpose not in ShipmentVerificationChallenge.Purpose.values:
            return Response({"detail": "purpose must be collection or delivery."}, status=status.HTTP_400_BAD_REQUEST)
        customer = shipment.order.user
        if not customer.is_active or not customer.email or not customer.email_verified:
            return Response({"detail": "The customer must have an active account and verified email before a challenge can be issued."}, status=status.HTTP_409_CONFLICT)
        if purpose == ShipmentVerificationChallenge.Purpose.COLLECTION and shipment.status not in {Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP}:
            return Response({"detail": "Customer collection verification is available only while the shipment is being prepared or held for collection."}, status=status.HTTP_409_CONFLICT)
        if purpose == ShipmentVerificationChallenge.Purpose.DELIVERY and shipment.status not in {Shipment.Status.OUT_FOR_DELIVERY, Shipment.Status.IN_TRANSIT}:
            return Response({"detail": "Delivery verification is available only for an active shipment."}, status=status.HTTP_409_CONFLICT)
        from .verification import issue_shipment_challenge
        try:
            challenge = issue_shipment_challenge(shipment=shipment, purpose=purpose, actor=request.user)
        except ValueError:
            return Response({"detail": "The verification request limit was reached. Please wait before trying again."}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        except Exception:
            return Response({"detail": "The verification email could not be delivered. Check the configured email service and try again."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({
            "challenge_id": challenge.pk,
            "purpose": challenge.purpose,
            "expires_at": challenge.expires_at,
            "destination_hint": challenge.destination_hint,
            "detail": "A one-time verification code was sent to the customer's verified email.",
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="verification/confirm")
    @transaction.atomic
    def confirm_verification(self, request, pk=None):
        """Require both the customer's active QR token and shipment-bound OTP."""
        if not has_division_access(request.user, "logistics", "supervisor"):
            return Response({"detail": "ETG Logistics supervisor access is required."}, status=status.HTTP_403_FORBIDDEN)
        shipment = Shipment.objects.select_for_update().select_related("order__user").filter(pk=pk).first()
        if shipment is None:
            return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
        challenge_id = request.data.get("challenge_id")
        if isinstance(challenge_id, bool) or not str(challenge_id).isascii() or not str(challenge_id).isdigit():
            return Response({"detail": "challenge_id must be a positive integer."}, status=status.HTTP_400_BAD_REQUEST)
        challenge_id = int(challenge_id)
        if challenge_id < 1:
            return Response({"detail": "challenge_id must be a positive integer."}, status=status.HTTP_400_BAD_REQUEST)
        raw_code = request.data.get("code", "")
        raw_qr_token = request.data.get("qr_token", "")
        if not isinstance(raw_code, str) or not isinstance(raw_qr_token, str):
            return Response({"detail": "code and qr_token must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        code = raw_code.strip()
        qr_token = raw_qr_token.strip()
        if not code.isascii() or not code.isdecimal() or len(code) != 6 or not qr_token or len(qr_token) > 200 or any(ord(char) < 32 for char in qr_token):
            return Response({"detail": "A six-digit OTP and customer QR token are required."}, status=status.HTTP_400_BAD_REQUEST)
        challenge = ShipmentVerificationChallenge.objects.select_for_update().filter(
            pk=challenge_id, shipment=shipment, consumed_at__isnull=True,
            expires_at__gt=timezone.now(), attempts__lt=5,
        ).first()
        if challenge is None:
            return Response({"detail": "Challenge is invalid, expired, consumed or belongs to another shipment."}, status=status.HTTP_409_CONFLICT)
        from users.verification import verify_qr_token
        credential = verify_qr_token(qr_token)
        if credential is None or credential.user_id != shipment.order.user_id:
            challenge.attempts += 1
            challenge.save(update_fields=["attempts"])
            ShipmentVerificationEvent.objects.create(
                challenge=challenge, actor=request.user, purpose=challenge.purpose,
                result="rejected", detail="Customer QR did not match this order.",
            )
            return Response({"detail": "Customer QR is invalid or does not belong to this order."}, status=status.HTTP_400_BAD_REQUEST)
        from .verification import consume_shipment_challenge
        if not consume_shipment_challenge(challenge=challenge, code=code):
            ShipmentVerificationEvent.objects.create(
                challenge=challenge, actor=request.user, purpose=challenge.purpose,
                result="rejected", detail="OTP was invalid or expired.",
            )
            return Response({"detail": "OTP is invalid or the challenge has expired."}, status=status.HTTP_400_BAD_REQUEST)
        ShipmentVerificationEvent.objects.create(
            challenge=challenge, actor=request.user, purpose=challenge.purpose,
            result="verified", detail="Customer QR and shipment OTP both verified.",
        )
        return Response({
            "verified": True,
            "purpose": challenge.purpose,
            "shipment_id": shipment.pk,
            "tracking_number": shipment.tracking_number,
            "detail": "Customer identity and shipment-specific OTP verified. Complete the normal fulfilment status and delivery-proof workflow separately.",
        })

    @action(detail=True, methods=["get"], url_path="verification/history")
    def verification_history(self, request, pk=None):
        """Staff-only recent verification audit for one shipment; excludes customer PII."""
        if not has_division_access(request.user, "logistics", "viewer"):
            return Response({"detail": "ETG Logistics viewer access is required."}, status=status.HTTP_403_FORBIDDEN)
        shipment = Shipment.objects.filter(pk=pk).first()
        if shipment is None:
            return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
        events = ShipmentVerificationEvent.objects.filter(
            challenge__shipment=shipment
        ).select_related("actor", "challenge").order_by("-created_at")[:20]
        return Response({
            "shipment_id": shipment.pk,
            "tracking_number": shipment.tracking_number,
            "results": [{
                "purpose": event.purpose,
                "result": event.result,
                "detail": event.detail,
                "performed_by": event.actor.get_username(),
                "timestamp": event.created_at,
            } for event in events],
        })

    @action(detail=False, methods=["get"], url_path="operations-summary")
    def operations_summary(self, request):
        """Staff-only aggregate logistics dashboard; never returns customer-level data."""
        if not has_division_access(request.user, "logistics", "viewer"):
            return Response(
                {"detail": "ETG Logistics viewer access is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        from .models import SellerItemFulfilment, SellerItemFulfilmentEvent

        today = timezone.localdate()
        month_start = today.replace(day=1)
        active_statuses = [
            Shipment.Status.PENDING,
            Shipment.Status.PROCESSING,
            Shipment.Status.PICKED_UP,
            Shipment.Status.IN_TRANSIT,
            Shipment.Status.OUT_FOR_DELIVERY,
        ]
        status_counts = {value: 0 for value, _label in Shipment.Status.choices}
        status_counts.update({
            row["status"]: row["count"]
            for row in Shipment.objects.values("status").annotate(count=Count("pk"))
        })
        handover_counts = {value: 0 for value, _label in SellerItemFulfilment.Status.choices}
        handover_counts.update({
            row["status"]: row["count"]
            for row in SellerItemFulfilment.objects.values("status").annotate(count=Count("pk"))
        })
        overdue = Shipment.objects.filter(
            status__in=active_statuses,
            estimated_delivery__lt=today,
        ).count()
        exception_shipments = Shipment.objects.filter(
            events__event_type__in=[
                ShipmentEvent.EventType.EXCEPTION,
                ShipmentEvent.EventType.ATTEMPTED_DELIVERY,
                ShipmentEvent.EventType.LOST,
            ]
        ).distinct().count()

        # Separate the seller preparation queue from carrier-ready shipments.
        # Only processing shipments can be awaiting carrier pickup.
        incomplete_order_ids = SellerItemFulfilment.objects.exclude(
            status=SellerItemFulfilment.Status.HANDED_OVER
        ).values_list("order_item__order_id", flat=True).distinct()
        processing_shipments = Shipment.objects.filter(
            status=Shipment.Status.PROCESSING
        )
        awaiting_seller_handover = processing_shipments.filter(
            order_id__in=incomplete_order_ids
        ).count()
        ready_for_carrier_pickup = processing_shipments.exclude(
            order_id__in=incomplete_order_ids
        ).count()

        recent_verified_delivery_ids = ShipmentVerificationEvent.objects.filter(
            purpose=ShipmentVerificationChallenge.Purpose.DELIVERY,
            result="verified",
            created_at__gte=timezone.now() - timedelta(minutes=15),
        ).values_list("challenge__shipment_id", flat=True)
        awaiting_customer_verification = Shipment.objects.filter(
            status=Shipment.Status.OUT_FOR_DELIVERY
        ).exclude(pk__in=recent_verified_delivery_ids).count()
        rejected_verifications_today = ShipmentVerificationEvent.objects.filter(
            result="rejected", created_at__date=today
        ).count()

        # Aggregate exception workload and SLA performance without exposing
        # shipment descriptions, addresses or customer identifiers.
        exception_events = list(ShipmentEvent.objects.filter(
            event_type__in=[
                ShipmentEvent.EventType.EXCEPTION,
                ShipmentEvent.EventType.ATTEMPTED_DELIVERY,
                ShipmentEvent.EventType.LOST,
            ]
        ).only("pk", "timestamp"))
        exception_content_type = ContentType.objects.get_for_model(ShipmentEvent)
        exception_ids = [str(event.pk) for event in exception_events]
        audit_rows = LogEntry.objects.filter(
            content_type=exception_content_type,
            object_id__in=exception_ids,
            action_flag=CHANGE,
        ).order_by("action_time") if exception_ids else []
        latest_reviews = {}
        for audit in audit_rows:
            try:
                payload = json.loads(audit.change_message)
                if payload:
                    latest_reviews[audit.object_id] = (audit, payload[0])
            except (TypeError, ValueError, IndexError):
                continue
        exception_open = exception_escalated = exception_overdue = 0
        exception_resolved_today = exception_resolved_month = 0
        now = timezone.now()
        for event in exception_events:
            review = latest_reviews.get(str(event.pk))
            if review:
                audit, payload = review
                if payload.get("decision") == "resolved":
                    exception_resolved_today += int(audit.action_time.date() == today)
                    exception_resolved_month += int(audit.action_time.date() >= month_start)
                    continue
                if payload.get("decision") == "escalated":
                    exception_escalated += 1
            else:
                payload = {}
            exception_open += 1
            due_value = payload.get("due_at")
            try:
                due_at = datetime.fromisoformat(due_value) if due_value else event.timestamp + timedelta(hours=4)
                if timezone.is_naive(due_at):
                    due_at = timezone.make_aware(due_at, timezone.get_current_timezone())
                exception_overdue += int(now > due_at)
            except (TypeError, ValueError):
                exception_overdue += int(now > event.timestamp + timedelta(hours=4))

        delivered_scored = Shipment.objects.filter(
            status=Shipment.Status.DELIVERED,
            actual_delivery_date__isnull=False,
            estimated_delivery__isnull=False,
        )
        delivery_score = delivered_scored.aggregate(
            total=Count("pk"),
            on_time=Count("pk", filter=Q(actual_delivery_date__lte=F("estimated_delivery"))),
            late=Count("pk", filter=Q(actual_delivery_date__gt=F("estimated_delivery"))),
        )
        scored_total = delivery_score["total"] or 0
        on_time_total = delivery_score["on_time"] or 0
        trend_start = today - timedelta(days=6)
        delivery_trend = [
            {
                "date": (trend_start + timedelta(days=offset)).isoformat(),
                "delivered": Shipment.objects.filter(
                    status=Shipment.Status.DELIVERED,
                    actual_delivery_date=trend_start + timedelta(days=offset),
                ).count(),
            }
            for offset in range(7)
        ]

        # Carrier reporting uses only the carrier label recorded on each shipment.
        # Counts are distinct because exception-event joins may match several rows.
        carrier_rows = Shipment.objects.values("carrier").annotate(
            total=Count("pk", distinct=True),
            active=Count("pk", filter=Q(status__in=active_statuses), distinct=True),
            delivered=Count("pk", filter=Q(status=Shipment.Status.DELIVERED), distinct=True),
            scored=Count("pk", filter=Q(
                status=Shipment.Status.DELIVERED,
                actual_delivery_date__isnull=False,
                estimated_delivery__isnull=False,
            ), distinct=True),
            on_time=Count("pk", filter=Q(
                status=Shipment.Status.DELIVERED,
                actual_delivery_date__isnull=False,
                estimated_delivery__isnull=False,
                actual_delivery_date__lte=F("estimated_delivery"),
            ), distinct=True),
            late=Count("pk", filter=Q(
                status=Shipment.Status.DELIVERED,
                actual_delivery_date__isnull=False,
                estimated_delivery__isnull=False,
                actual_delivery_date__gt=F("estimated_delivery"),
            ), distinct=True),
            without_estimate=Count("pk", filter=Q(
                status=Shipment.Status.DELIVERED,
                actual_delivery_date__isnull=False,
                estimated_delivery__isnull=True,
            ), distinct=True),
            exceptions=Count("pk", filter=Q(events__event_type__in=[
                ShipmentEvent.EventType.EXCEPTION,
                ShipmentEvent.EventType.ATTEMPTED_DELIVERY,
                ShipmentEvent.EventType.LOST,
            ]), distinct=True),
        ).order_by("carrier")
        carrier_totals = {}
        for row in carrier_rows:
            carrier_name = (row["carrier"] or "").strip() or "Unassigned"
            item = carrier_totals.setdefault(carrier_name, {
                "carrier": carrier_name, "total": 0, "active": 0, "delivered": 0,
                "scored": 0, "on_time": 0, "late": 0,
                "without_estimate": 0, "exceptions": 0,
            })
            for field in ("total", "active", "delivered", "scored", "on_time", "late", "without_estimate", "exceptions"):
                item[field] += row[field] or 0
        carrier_performance = []
        for item in sorted(carrier_totals.values(), key=lambda value: value["carrier"].casefold()):
            item["on_time_rate_percent"] = round((item["on_time"] / item["scored"]) * 100, 1) if item["scored"] else None
            carrier_performance.append(item)

        # Driver performance is calculated from retained dispatch history and
        # shipment outcomes; no customer contact or destination data is exposed.
        driver_rows = ShipmentAssignment.objects.values(
            "driver_id", "driver__full_name", "partner__name"
        ).annotate(
            total_assignments=Count("pk", distinct=True),
            active_assignments=Count("pk", filter=Q(active=True), distinct=True),
            completed_deliveries=Count("pk", filter=Q(
                active=False, released_at__isnull=False,
                events__action="released",
                shipment__status=Shipment.Status.DELIVERED,
            ), distinct=True),
            scored_deliveries=Count("pk", filter=Q(
                active=False, released_at__isnull=False,
                events__action="released",
                shipment__status=Shipment.Status.DELIVERED,
                shipment__actual_delivery_date__isnull=False,
                shipment__estimated_delivery__isnull=False,
            ), distinct=True),
            on_time_deliveries=Count("pk", filter=Q(
                active=False, released_at__isnull=False,
                events__action="released",
                shipment__status=Shipment.Status.DELIVERED,
                shipment__actual_delivery_date__isnull=False,
                shipment__estimated_delivery__isnull=False,
                shipment__actual_delivery_date__lte=F("shipment__estimated_delivery"),
            ), distinct=True),
            late_deliveries=Count("pk", filter=Q(
                active=False, released_at__isnull=False,
                events__action="released",
                shipment__status=Shipment.Status.DELIVERED,
                shipment__actual_delivery_date__isnull=False,
                shipment__estimated_delivery__isnull=False,
                shipment__actual_delivery_date__gt=F("shipment__estimated_delivery"),
            ), distinct=True),
            delivery_exceptions=Count("pk", filter=Q(
                shipment__events__event_type__in=[
                    ShipmentEvent.EventType.EXCEPTION,
                    ShipmentEvent.EventType.ATTEMPTED_DELIVERY,
                    ShipmentEvent.EventType.LOST,
                ]
            ), distinct=True),
            completed_last_7_days=Count("pk", filter=Q(
                active=False, released_at__date__gte=trend_start,
                released_at__date__lte=today,
                shipment__status=Shipment.Status.DELIVERED,
            ), distinct=True),
        ).order_by("driver__full_name", "driver_id")
        driver_durations = {}
        completed_assignments = ShipmentAssignment.objects.filter(
            active=False, released_at__isnull=False,
            events__action="released",
            shipment__status=Shipment.Status.DELIVERED,
        ).values("driver_id", "assigned_at", "released_at")
        for assignment in completed_assignments:
            elapsed = (assignment["released_at"] - assignment["assigned_at"]).total_seconds() / 3600
            bucket = driver_durations.setdefault(assignment["driver_id"], [])
            if elapsed >= 0:
                bucket.append(elapsed)
        driver_performance = []
        for row in driver_rows:
            total = row["total_assignments"] or 0
            completed = row["completed_deliveries"] or 0
            scored = row["scored_deliveries"] or 0
            durations = driver_durations.get(row["driver_id"], [])
            driver_performance.append({
                "driver_id": row["driver_id"],
                "driver": row["driver__full_name"],
                "partner": row["partner__name"],
                "total_assignments": total,
                "active_assignments": row["active_assignments"] or 0,
                "completed_deliveries": completed,
                "completion_rate_percent": round((completed / total) * 100, 1) if total else None,
                "scored_deliveries": scored,
                "on_time_deliveries": row["on_time_deliveries"] or 0,
                "late_deliveries": row["late_deliveries"] or 0,
                "on_time_rate_percent": round((row["on_time_deliveries"] / scored) * 100, 1) if scored else None,
                "delivery_exceptions": row["delivery_exceptions"] or 0,
                "completed_last_7_days": row["completed_last_7_days"] or 0,
                "average_assignment_hours": round(sum(durations) / len(durations), 1) if durations else None,
            })

        # Measure seller preparation from the first accepted event to handover.
        # Event timestamps are append-only; current updated_at is not a historical metric.
        handover_events = SellerItemFulfilmentEvent.objects.filter(
            new_status__in=[
                SellerItemFulfilment.Status.ACCEPTED,
                SellerItemFulfilment.Status.HANDED_OVER,
            ]
        ).order_by("created_at", "pk").values(
            "fulfilment_id", "new_status", "created_at"
        )
        handover_timestamps = {}
        for event in handover_events:
            state = handover_timestamps.setdefault(event["fulfilment_id"], {})
            state.setdefault(event["new_status"], event["created_at"])
        handover_durations = []
        handover_completed_at = []
        completed_without_acceptance = 0
        for state in handover_timestamps.values():
            handed_over_at = state.get(SellerItemFulfilment.Status.HANDED_OVER)
            if not handed_over_at:
                continue
            accepted_at = state.get(SellerItemFulfilment.Status.ACCEPTED)
            if not accepted_at or handed_over_at < accepted_at:
                completed_without_acceptance += 1
                continue
            handover_durations.append((handed_over_at - accepted_at).total_seconds() / 3600)
            handover_completed_at.append(handed_over_at)
        sorted_handover_hours = sorted(handover_durations)
        completed_timed = len(sorted_handover_hours)
        median_handover_hours = (
            sorted_handover_hours[completed_timed // 2]
            if completed_timed and completed_timed % 2
            else (
                (sorted_handover_hours[completed_timed // 2 - 1] + sorted_handover_hours[completed_timed // 2]) / 2
                if completed_timed else None
            )
        )
        within_24_hours = sum(hours <= 24 for hours in sorted_handover_hours)
        handover_trend = [
            {
                "date": (trend_start + timedelta(days=offset)).isoformat(),
                "handed_over": sum(
                    completed_at.date() == trend_start + timedelta(days=offset)
                    for completed_at in handover_completed_at
                ),
            }
            for offset in range(7)
        ]

        return Response({
            "as_of": timezone.now(),
            "carrier_performance": {
                "carrier_count": len(carrier_performance),
                "carriers": carrier_performance,
                "measurement_note": "Groups use the shipment's recorded carrier label. On-time rate includes delivered shipments with both estimated and actual dates; external carrier feeds are not connected.",
            },
            "driver_performance": {
                "driver_count": len(driver_performance),
                "drivers": driver_performance,
                "measurement_note": "Completed delivery and timing metrics use released assignment records linked to delivered shipments. On-time rates exclude deliveries without both actual and estimated dates. Exceptions count distinct shipments with recorded exception, attempted-delivery or lost events. Assignment duration is elapsed time from dispatch assignment to recorded release.",
            },
            "delivery_performance": {
                "delivered_with_estimate": scored_total,
                "on_time": on_time_total,
                "late": delivery_score["late"] or 0,
                "without_estimate": Shipment.objects.filter(
                    status=Shipment.Status.DELIVERED,
                    actual_delivery_date__isnull=False,
                    estimated_delivery__isnull=True,
                ).count(),
                "on_time_rate_percent": round((on_time_total / scored_total) * 100, 1) if scored_total else None,
                "trend_last_7_days": delivery_trend,
                "measurement_note": "On-time rate uses delivered shipments with both estimated and actual delivery dates. Shipments without an estimate are reported separately.",
            },
            "shipments": {
                "total": Shipment.objects.count(),
                "by_status": status_counts,
                "overdue_active": overdue,
                "delivered_today": Shipment.objects.filter(
                    status=Shipment.Status.DELIVERED, actual_delivery_date=today
                ).count(),
                "delivered_this_month": Shipment.objects.filter(
                    status=Shipment.Status.DELIVERED,
                    actual_delivery_date__gte=month_start,
                    actual_delivery_date__lte=today,
                ).count(),
                "with_delivery_exceptions": exception_shipments,
                "awaiting_seller_handover": awaiting_seller_handover,
                "ready_for_carrier_pickup": ready_for_carrier_pickup,
                "awaiting_customer_verification": awaiting_customer_verification,
            },
            "verification": {
                "rejected_today": rejected_verifications_today,
            },
            "exception_review": {
                "open_count": exception_open,
                "escalated_count": exception_escalated,
                "overdue_count": exception_overdue,
                "resolved_today": exception_resolved_today,
                "resolved_this_month": exception_resolved_month,
                "review_sla_hours": 4,
            },
            "seller_handover_performance": {
                "completed_with_timing": completed_timed,
                "average_hours_to_handover": round(sum(sorted_handover_hours) / completed_timed, 1) if completed_timed else None,
                "median_hours_to_handover": round(median_handover_hours, 1) if median_handover_hours is not None else None,
                "within_24_hours": within_24_hours,
                "within_24_hours_rate_percent": round((within_24_hours / completed_timed) * 100, 1) if completed_timed else None,
                "completed_without_acceptance_event": completed_without_acceptance,
                "trend_last_7_days": handover_trend,
                "measurement_note": "Elapsed time is measured from the first accepted event to the first handover event; records without both valid timestamps are excluded.",
            },
            "seller_handover": {
                "total_items": SellerItemFulfilment.objects.count(),
                "by_status": handover_counts,
                "awaiting_handover": sum(
                    handover_counts.get(value, 0)
                    for value in [
                        SellerItemFulfilment.Status.PENDING,
                        SellerItemFulfilment.Status.ACCEPTED,
                        SellerItemFulfilment.Status.PREPARING,
                        SellerItemFulfilment.Status.READY,
                    ]
                ),
            },
        })


    @action(detail=False, methods=["get"], url_path="driver/assignments")
    def driver_assignments(self, request):
        driver = FleetDriver.objects.filter(user=request.user, active=True, partner__active=True).first()
        if driver is None:
            return Response({"detail": "This account is not linked to an active ETG driver profile."}, status=status.HTTP_403_FORBIDDEN)
        assignments = ShipmentAssignment.objects.filter(
            driver=driver, active=True, shipment__status__in=[
                Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP,
                Shipment.Status.IN_TRANSIT, Shipment.Status.OUT_FOR_DELIVERY,
            ],
        ).select_related("shipment", "partner", "vehicle").order_by("-assigned_at")
        return Response({"driver": {"name": driver.full_name, "partner": driver.partner.name},
            "results": [{"assignment_id": item.pk, "shipment_id": item.shipment_id,
                "tracking_number": item.shipment.tracking_number, "status": item.shipment.status,
                "status_display": item.shipment.get_status_display(),
                "vehicle": item.vehicle.registration_number, "vehicle_type": item.vehicle.vehicle_type,
                "assigned_at": item.assigned_at} for item in assignments]})

    @action(detail=False, methods=["get"], url_path="driver/history")
    def driver_history(self, request):
        """Return only this driver's own completed delivery assignment history."""
        driver = FleetDriver.objects.filter(user=request.user, active=True, partner__active=True).first()
        if driver is None:
            return Response({"detail": "This account is not linked to an active ETG driver profile."}, status=status.HTTP_403_FORBIDDEN)
        assignments = ShipmentAssignment.objects.filter(
            driver=driver, active=False, released_at__isnull=False,
            events__action="released",
            shipment__status=Shipment.Status.DELIVERED,
        ).select_related("shipment", "partner", "vehicle").order_by("-released_at")[:50]
        results = []
        for item in assignments:
            elapsed = (item.released_at - item.assigned_at).total_seconds() / 3600
            results.append({
                "assignment_id": item.pk,
                "shipment_id": item.shipment_id,
                "tracking_number": item.shipment.tracking_number,
                "status": item.shipment.status,
                "status_display": item.shipment.get_status_display(),
                "vehicle": item.vehicle.registration_number,
                "partner": item.partner.name,
                "assigned_at": item.assigned_at,
                "released_at": item.released_at,
                "delivery_date": item.shipment.actual_delivery_date,
                "assignment_hours": round(elapsed, 1) if elapsed >= 0 else None,
            })
        return Response({"driver": {"name": driver.full_name}, "count": len(results), "results": results})

    @action(detail=True, methods=["post"], url_path="driver/location")
    @transaction.atomic
    def driver_location(self, request, pk=None):
        driver = FleetDriver.objects.filter(user=request.user, active=True, partner__active=True).first()
        if driver is None:
            return Response({"detail": "This account is not linked to an active ETG driver profile."}, status=status.HTTP_403_FORBIDDEN)
        assignment = ShipmentAssignment.objects.select_for_update().filter(
            shipment_id=pk, driver=driver, active=True,
            shipment__status__in=[Shipment.Status.PICKED_UP, Shipment.Status.IN_TRANSIT, Shipment.Status.OUT_FOR_DELIVERY],
        ).select_related("shipment").first()
        if assignment is None:
            return Response({"detail": "No active delivery assignment was found for this account."}, status=status.HTTP_404_NOT_FOUND)
        try:
            latitude = float(request.data.get("latitude"))
            longitude = float(request.data.get("longitude"))
            accuracy = float(request.data.get("accuracy")) if request.data.get("accuracy") not in (None, "") else None
        except (TypeError, ValueError):
            return Response({"detail": "Valid latitude and longitude are required."}, status=status.HTTP_400_BAD_REQUEST)
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return Response({"detail": "Coordinates are outside valid geographic ranges."}, status=status.HTTP_400_BAD_REQUEST)
        if accuracy is not None and not (0 <= accuracy <= 10000):
            return Response({"detail": "Accuracy must be between 0 and 10000 metres."}, status=status.HTTP_400_BAD_REQUEST)
        shipment = assignment.shipment
        ShipmentLocation.objects.create(shipment=shipment, latitude=latitude, longitude=longitude,
            accuracy=accuracy, status=shipment.status,
            status_note="Driver location shared voluntarily from the ETG driver portal.")
        shipment.current_latitude, shipment.current_longitude = latitude, longitude
        shipment.last_location_update = timezone.now()
        shipment.save(update_fields=["current_latitude", "current_longitude", "last_location_update", "updated_at"])
        return Response({"recorded": True, "shipment_id": shipment.pk, "recorded_at": shipment.last_location_update})


    @action(detail=True, methods=["post"], url_path="driver/progress")
    @transaction.atomic
    def driver_progress(self, request, pk=None):
        """Allow the assigned driver to advance only the next safe delivery stage."""
        driver = FleetDriver.objects.filter(user=request.user, active=True, partner__active=True).first()
        if driver is None:
            return Response({"detail": "This account is not linked to an active ETG driver profile."}, status=status.HTTP_403_FORBIDDEN)
        assignment = ShipmentAssignment.objects.select_for_update().filter(
            shipment_id=pk, driver=driver, active=True,
            shipment__status__in=[Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP, Shipment.Status.IN_TRANSIT],
        ).select_related("shipment").first()
        if assignment is None:
            return Response({"detail": "No active shipment eligible for a driver progress update was found."}, status=status.HTTP_404_NOT_FOUND)
        shipment = assignment.shipment
        next_status = {
            Shipment.Status.PROCESSING: Shipment.Status.PICKED_UP,
            Shipment.Status.PICKED_UP: Shipment.Status.IN_TRANSIT,
            Shipment.Status.IN_TRANSIT: Shipment.Status.OUT_FOR_DELIVERY,
        }.get(shipment.status)
        raw_status = request.data.get("status", "")
        if not isinstance(raw_status, str):
            return Response({"detail": "status must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        requested_status = raw_status.strip()
        if requested_status != next_status:
            return Response({
                "detail": "Drivers may only confirm the next permitted stage. Delivery completion requires staff verification and proof.",
                "current_status": shipment.status, "allowed_next_status": next_status,
            }, status=status.HTTP_409_CONFLICT)
        note = request.data.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 500 or any(ord(char) < 32 and ord(char) != 9 for char in note):
            return Response({"detail": "note must be text no longer than 500 characters."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            shipment = transition_shipment(
                shipment_id=shipment.pk, new_status=next_status, actor=request.user,
                note=("Driver update: " + note.strip())[:500] if note.strip() else "Progress confirmed by assigned driver.",
            )
        except ValueError:
            return Response({"detail": "Shipment progress conflicts with the current shipment state."}, status=status.HTTP_409_CONFLICT)
        return Response({
            "shipment_id": shipment.pk, "tracking_number": shipment.tracking_number,
            "status": shipment.status, "status_display": shipment.get_status_display(),
            "detail": "Shipment progress recorded.",
        })

    @action(detail=False, methods=["get"], url_path="dispatch-board")
    def dispatch_board(self, request):
        """Staff-only prioritised dispatch queue and live resource workload; no customer location data."""
        if not has_division_access(request.user, "logistics", "viewer"):
            return Response({"detail": "ETG Logistics viewer access is required."}, status=status.HTTP_403_FORBIDDEN)
        today = timezone.localdate()
        now = timezone.now()
        trend_start = today - timedelta(days=6)
        shipments = Shipment.objects.filter(
            status__in=[Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP]
        ).select_related("order").prefetch_related(
            "assignments__partner", "assignments__driver", "assignments__vehicle"
        ).order_by("created_at")
        results = []
        for shipment in shipments:
            assignment = shipment.assignments.filter(active=True).select_related("partner", "driver", "vehicle").first()
            age_hours = max(0, round((now - shipment.created_at).total_seconds() / 3600, 1))
            if shipment.estimated_delivery and shipment.estimated_delivery < today:
                priority, priority_rank = "Overdue", 0
            elif shipment.estimated_delivery == today:
                priority, priority_rank = "Due today", 1
            elif shipment.estimated_delivery is None:
                priority, priority_rank = "Needs delivery estimate", 2
            else:
                priority, priority_rank = "Scheduled", 3
            results.append({
                "shipment_id": shipment.pk,
                "tracking_number": shipment.tracking_number,
                "status": shipment.status,
                "carrier": shipment.carrier,
                "created_at": shipment.created_at,
                "waiting_hours": age_hours,
                "estimated_delivery": shipment.estimated_delivery,
                "priority": priority,
                "assigned": bool(assignment),
                "assignment": ({
                    "id": assignment.pk,
                    "partner": assignment.partner.name,
                    "driver": assignment.driver.full_name,
                    "driver_id": assignment.driver_id,
                    "vehicle": assignment.vehicle.registration_number,
                    "vehicle_id": assignment.vehicle_id,
                    "assigned_at": assignment.assigned_at,
                } if assignment else None),
                "_priority_rank": priority_rank,
            })
        results.sort(key=lambda row: (row["_priority_rank"], -row["waiting_hours"]))
        for row in results:
            row.pop("_priority_rank", None)
        driver_qs = FleetDriver.objects.filter(active=True, partner__active=True).annotate(
            active_assignment_count=Count("assignments", filter=Q(assignments__active=True), distinct=True),
            active_shipment_id=Max("assignments__shipment_id", filter=Q(assignments__active=True)),
            completed_last_7_days=Count(
                "assignments",
                filter=Q(
                    assignments__active=False,
                    assignments__events__action="released",
                    assignments__shipment__status=Shipment.Status.DELIVERED,
                    assignments__released_at__date__gte=trend_start,
                    assignments__released_at__date__lte=today,
                ),
                distinct=True,
            ),
        ).order_by("full_name")
        drivers = [{
            "id": driver.pk,
            "partner_id": driver.partner_id,
            "full_name": driver.full_name,
            "active_assignment": driver.active_assignment_count > 0,
            "active_shipment_id": driver.active_shipment_id if driver.active_assignment_count else None,
            "completed_last_7_days": driver.completed_last_7_days,
        } for driver in driver_qs]
        vehicle_qs = FleetVehicle.objects.filter(active=True, partner__active=True).annotate(
            active_assignment_count=Count("assignments", filter=Q(assignments__active=True), distinct=True),
            active_shipment_id=F("assignments__shipment_id"),
        ).order_by("registration_number")
        vehicles = [{
            "id": vehicle.pk,
            "partner_id": vehicle.partner_id,
            "registration_number": vehicle.registration_number,
            "vehicle_type": vehicle.vehicle_type,
            "active_assignment": vehicle.active_assignment_count > 0,
            "active_shipment_id": vehicle.active_shipment_id if vehicle.active_assignment_count else None,
        } for vehicle in vehicle_qs]
        partners = list(DeliveryPartner.objects.filter(active=True).values("id", "name").order_by("name"))
        return Response({
            "count": len(results),
            "results": results,
            "partners": partners,
            "drivers": drivers,
            "vehicles": vehicles,
            "planning_note": "Queue priority uses recorded estimated delivery date, then longest waiting time. Driver and vehicle availability reflects active assignments only; route optimisation and live traffic feeds are not connected.",
        })

    @action(detail=True, methods=["post"], url_path="assign")
    @transaction.atomic
    def assign_dispatch(self, request, pk=None):
        """Assign or reassign one eligible shipment to an available partner, driver and vehicle."""
        if not has_division_access(request.user, "logistics", "supervisor"):
            return Response({"detail": "ETG Logistics supervisor access is required."}, status=status.HTTP_403_FORBIDDEN)
        shipment = Shipment.objects.select_for_update().filter(pk=pk).first()
        if shipment is None:
            return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
        if shipment.status not in {Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP}:
            return Response({"detail": "Dispatch assignment is allowed only for processing or picked-up shipments."}, status=status.HTTP_409_CONFLICT)
        try:
            partner = DeliveryPartner.objects.select_for_update().get(pk=request.data.get("partner_id"), active=True)
            driver = FleetDriver.objects.select_for_update().get(pk=request.data.get("driver_id"), active=True)
            vehicle = FleetVehicle.objects.select_for_update().get(pk=request.data.get("vehicle_id"), active=True)
        except (DeliveryPartner.DoesNotExist, FleetDriver.DoesNotExist, FleetVehicle.DoesNotExist, TypeError, ValueError):
            return Response({"detail": "Select an existing active partner, driver and vehicle."}, status=status.HTTP_400_BAD_REQUEST)
        if driver.partner_id != partner.pk or vehicle.partner_id != partner.pk:
            return Response({"detail": "The selected driver and vehicle must belong to the selected delivery partner."}, status=status.HTTP_400_BAD_REQUEST)
        note = request.data.get("note", "")
        if not isinstance(note, str) or len(note) > 500 or any(ord(char) < 32 and ord(char) != 9 for char in note) or any(ord(char) == 127 for char in note):
            return Response({"detail": "note must be plain text, no longer than 500 characters, and contain no control characters."}, status=status.HTTP_400_BAD_REQUEST)
        if ShipmentAssignment.objects.filter(driver=driver, active=True).exclude(shipment=shipment).exists():
            return Response({"detail": "The selected driver is already assigned to another active shipment."}, status=status.HTTP_409_CONFLICT)
        if ShipmentAssignment.objects.filter(vehicle=vehicle, active=True).exclude(shipment=shipment).exists():
            return Response({"detail": "The selected vehicle is already assigned to another active shipment."}, status=status.HTTP_409_CONFLICT)
        previous = ShipmentAssignment.objects.select_for_update().filter(shipment=shipment, active=True).first()
        action_name = "reassigned" if previous else "assigned"
        if previous:
            previous.active = False
            previous.released_at = timezone.now()
            previous.save(update_fields=["active", "released_at"])
        assignment = ShipmentAssignment.objects.create(
            shipment=shipment, partner=partner, driver=driver, vehicle=vehicle,
            assigned_by=request.user, note=note.strip(),
        )
        ShipmentAssignmentEvent.objects.create(
            assignment=assignment, actor=request.user, action=action_name,
            detail=note.strip() or f"{action_name.title()} to {partner.name}.",
        )
        return Response({
            "assignment_id": assignment.pk,
            "shipment_id": shipment.pk,
            "tracking_number": shipment.tracking_number,
            "partner": partner.name,
            "driver": driver.full_name,
            "vehicle": vehicle.registration_number,
            "assigned_at": assignment.assigned_at,
            "action": action_name,
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="transition")
    @transaction.atomic
    def transition(self, request, pk=None):
        if not has_division_access(request.user, "logistics", "supervisor"):
            return Response({"detail": "ETG Logistics supervisor access is required."}, status=status.HTTP_403_FORBIDDEN)
        new_status = request.data.get("status")
        note = request.data.get("note", "")
        delivery_proof = request.data.get("delivery_proof")
        if not isinstance(new_status, str):
            return Response({"detail": "status must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(note, str) or len(note) > 2000 or any(ord(char) < 32 and ord(char) != 9 for char in note) or any(ord(char) == 127 for char in note):
            return Response({"detail": "note must be plain text, no longer than 2000 characters, and contain no control characters."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            shipment = transition_shipment(
                shipment_id=pk,
                new_status=new_status,
                actor=request.user,
                note=note,
                delivery_proof=delivery_proof,
            )
        except Shipment.DoesNotExist:
            return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError:
            return Response({"detail": "The shipment status cannot be changed from its current state."}, status=status.HTTP_409_CONFLICT)
        return Response(ShipmentSerializer(shipment).data)

    @action(detail=False, methods=["get"], url_path="exceptions")
    def exceptions(self, request):
        """Staff-only exception queue; internal review notes never enter customer tracking."""
        if not has_division_access(request.user, "logistics", "viewer"):
            return Response({"detail": "ETG Logistics viewer access is required."}, status=status.HTTP_403_FORBIDDEN)

        content_type = ContentType.objects.get_for_model(ShipmentEvent)
        events = ShipmentEvent.objects.filter(
            event_type__in=[ShipmentEvent.EventType.EXCEPTION, ShipmentEvent.EventType.ATTEMPTED_DELIVERY, ShipmentEvent.EventType.LOST]
        ).select_related("shipment").order_by("-timestamp")
        results = []
        for event in events:
            logs = LogEntry.objects.filter(
                content_type=content_type, object_id=str(event.pk), action_flag=CHANGE
            ).order_by("-action_time")
            latest = None
            if logs:
                try:
                    payload = json.loads(logs[0].change_message)
                    latest = payload[0] if payload else None
                except (TypeError, ValueError, IndexError):
                    latest = None
            if latest and latest.get("decision") == "resolved":
                continue
            results.append({
                "event_id": event.pk,
                "shipment_id": event.shipment_id,
                "tracking_number": event.shipment.tracking_number,
                "shipment_status": event.shipment.status,
                "event_type": event.event_type,
                "title": event.title,
                "occurred_at": event.timestamp,
                "review_status": latest.get("decision") if latest else "open",
                "review_note": latest.get("note", "") if latest else "",
                "reviewed_at": logs[0].action_time if latest else None,
                "reviewed_by": logs[0].user.username if latest and logs[0].user_id else None,
                "assigned_to": latest.get("assigned_to") if latest else None,
                "due_at": latest.get("due_at") if latest and latest.get("due_at") else (event.timestamp + timedelta(hours=4)),
                "overdue": (
                    timezone.now() > datetime.fromisoformat(latest["due_at"])
                    if latest and latest.get("due_at")
                    else timezone.now() > event.timestamp + timedelta(hours=4)
                ),
            })
        return Response({
            "count": len(results),
            "overdue_count": sum(1 for item in results if item["overdue"]),
            "results": results,
        })

    @action(detail=True, methods=["post"], url_path="resolve-exception")
    @transaction.atomic
    def resolve_exception(self, request, pk=None):
        """Append a staff review record without editing/deleting the original shipment event."""
        if not has_division_access(request.user, "logistics", "supervisor"):
            return Response({"detail": "ETG Logistics supervisor access is required."}, status=status.HTTP_403_FORBIDDEN)
        shipment = Shipment.objects.select_for_update().filter(pk=pk).first()
        if shipment is None:
            return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
        event_id = request.data.get("event_id")
        if isinstance(event_id, bool) or not str(event_id).isascii() or not str(event_id).isdigit() or int(event_id) < 1:
            return Response({"detail": "event_id must be a positive integer."}, status=status.HTTP_400_BAD_REQUEST)
        event_id = int(event_id)
        raw_decision = request.data.get("decision", "")
        decision = raw_decision.strip().lower() if isinstance(raw_decision, str) else None
        note = request.data.get("note", "")
        if decision not in {"resolved", "escalated"}:
            return Response({"detail": "decision must be resolved or escalated."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(note, str) or len(note.strip()) < 5 or len(note) > 2000 or any(ord(char) < 32 and ord(char) != 9 for char in note):
            return Response({"detail": "A review note of 5 to 2000 characters is required."}, status=status.HTTP_400_BAD_REQUEST)
        event = ShipmentEvent.objects.select_for_update().filter(
            pk=event_id, shipment=shipment,
            event_type__in=[ShipmentEvent.EventType.EXCEPTION, ShipmentEvent.EventType.ATTEMPTED_DELIVERY, ShipmentEvent.EventType.LOST],
        ).first()
        if event is None:
            return Response({"detail": "Delivery exception event not found for this shipment."}, status=status.HTTP_404_NOT_FOUND)
        content_type = ContentType.objects.get_for_model(ShipmentEvent)
        prior = LogEntry.objects.filter(
            content_type=content_type, object_id=str(event.pk), action_flag=CHANGE
        ).order_by("-action_time").first()
        if prior:
            try:
                prior_payload = json.loads(prior.change_message)
            except (TypeError, ValueError):
                prior_payload = []
            if prior_payload and prior_payload[0].get("decision") == "resolved":
                return Response({"detail": "This exception has already been resolved."}, status=status.HTTP_409_CONFLICT)
        LogEntry.objects.log_action(
            user_id=request.user.pk,
            content_type_id=content_type.pk,
            object_id=event.pk,
            object_repr=str(event)[:200],
            action_flag=CHANGE,
            change_message=json.dumps([{
                "decision": decision,
                "note": note.strip(),
                "event_id": event.pk,
                "shipment_id": shipment.pk,
                "assigned_to": request.user.get_username() if decision == "escalated" else None,
                "due_at": (timezone.now() + timedelta(hours=4)).isoformat() if decision == "escalated" else None,
            }]),
        )
        return Response({
            "event_id": event.pk,
            "shipment_id": shipment.pk,
            "decision": decision,
            "note": note.strip(),
            "reviewed_at": timezone.now(),
            "assigned_to": request.user.get_username() if decision == "escalated" else None,
            "due_at": timezone.now() + timedelta(hours=4) if decision == "escalated" else None,
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="track")
    def track(self, request, pk=None):
        shipment = self.get_object()
        latest_location = shipment.locations.first()
        return Response({
            "tracking_number": shipment.tracking_number,
            "status": shipment.status,
            "status_display": shipment.get_status_display(),
            "carrier": shipment.carrier,
            "estimated_delivery": shipment.estimated_delivery,
            "current_latitude": shipment.current_latitude,
            "current_longitude": shipment.current_longitude,
            "last_location_update": shipment.last_location_update,
            "address": latest_location.address if latest_location else shipment.destination_address,
            "events": ShipmentEventSerializer(shipment.events.all()[:10], many=True).data,
            "locations": ShipmentLocationSerializer(shipment.locations.all()[:20], many=True).data,
        })

    @action(detail=True, methods=["post"], url_path="update-location")
    @transaction.atomic
    def update_location(self, request, pk=None):
        shipment = self.get_object()

        if not has_division_access(request.user, "logistics", "supervisor"):
            return Response({"detail": "ETG Logistics supervisor access is required."}, status=status.HTTP_403_FORBIDDEN)

        latitude = request.data.get("latitude")
        longitude = request.data.get("longitude")
        status_value = request.data.get("status", shipment.status)
        status_note = request.data.get("status_note", "")
        address = request.data.get("address", "")

        if latitude is None or longitude is None:
            return Response({"detail": "latitude and longitude are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (TypeError, ValueError):
            return Response({"detail": "Latitude and longitude must be valid numbers."}, status=status.HTTP_400_BAD_REQUEST)

        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            return Response({"detail": "Latitude and longitude must be finite numbers within their valid geographic ranges."}, status=status.HTTP_400_BAD_REQUEST)

        valid_statuses = dict(Shipment.Status.choices)
        if status_value == Shipment.Status.CANCELLED:
            return Response(
                {"detail": "Cancel the order through its order-cancellation workflow."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if status_value != shipment.status:
            return Response(
                {"detail": "Location updates cannot change fulfilment status. Use the authorised transition endpoint."},
                status=status.HTTP_409_CONFLICT,
            )
        if status_value not in valid_statuses:
            return Response(
                {"detail": "Invalid shipment status.", "allowed_statuses": list(valid_statuses.keys())},
                status=status.HTTP_400_BAD_REQUEST,
            )

        accuracy = request.data.get("accuracy")
        if accuracy not in (None, ""):
            try:
                accuracy = float(accuracy)
                if not math.isfinite(accuracy) or accuracy < 0:
                    raise ValueError
            except (TypeError, ValueError):
                return Response({"detail": "accuracy must be a non-negative number."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            accuracy = None

        if not isinstance(address, str) or not isinstance(status_note, str):
            return Response({"detail": "Address and status note must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if len(address) > 500 or len(status_note) > 255 or any(
            ord(char) < 32 and ord(char) != 9 or ord(char) == 127
            for value in (address, status_note) for char in value
        ):
            return Response({"detail": "Address or status note contains invalid characters or exceeds its length limit."}, status=status.HTTP_400_BAD_REQUEST)

        location = ShipmentLocation.objects.create(
            shipment=shipment,
            latitude=latitude,
            longitude=longitude,
            accuracy=accuracy,
            address=address,
            status=status_value,
            status_note=status_note,
        )

        shipment.status = status_value
        shipment.current_latitude = latitude
        shipment.current_longitude = longitude
        shipment.last_location_update = location.timestamp
        shipment.save(update_fields=["status", "current_latitude", "current_longitude", "last_location_update", "updated_at"])

        event_type_by_status = {
            Shipment.Status.PENDING: ShipmentEvent.EventType.CREATED,
            Shipment.Status.PROCESSING: ShipmentEvent.EventType.PROCESSING,
            Shipment.Status.PICKED_UP: ShipmentEvent.EventType.PICKED_UP,
            Shipment.Status.IN_TRANSIT: ShipmentEvent.EventType.DEPARTURE,
            Shipment.Status.OUT_FOR_DELIVERY: ShipmentEvent.EventType.OUT_FOR_DELIVERY,
            Shipment.Status.DELIVERED: ShipmentEvent.EventType.DELIVERED,
            Shipment.Status.RETURNED: ShipmentEvent.EventType.RETURNED,
        }
        ShipmentEvent.objects.create(
            shipment=shipment,
            event_type=event_type_by_status[status_value],
            title=f"Shipment status updated: {valid_statuses[status_value]}",
            description=status_note or "Location updated by the delivery team.",
            location=address,
            latitude=latitude,
            longitude=longitude,
            actor=request.user,
        )

        return Response({"shipment": ShipmentSerializer(shipment).data, "location": ShipmentLocationSerializer(location).data})


class ReturnRequestViewSet(viewsets.ModelViewSet):
    """Customer return initiation and staff-controlled collection/inspection."""

    serializer_class = ReturnRequestSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = ReturnRequest.objects.select_related("order", "user", "reviewed_by", "collected_by", "received_by").prefetch_related("events", "stock_disposition")
        if self.request.user.is_staff and has_division_access(self.request.user, "shopping", "viewer"):
            queryset = queryset.order_by("-created_at")
        else:
            queryset = queryset.filter(user=self.request.user).order_by("-created_at")
        # Optional order scoping keeps customer order-detail requests small and
        # avoids relying on a paginated client-side scan of every return.
        order_id = str(self.request.query_params.get("order_id", "")).strip()
        if order_id:
            if not order_id.isdigit() or int(order_id) < 1:
                return queryset.none()
            queryset = queryset.filter(order_id=int(order_id))
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        from orders.models import Order
        from notifications.services import create_notification
        order = serializer.validated_data["order"]
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.user_id != self.request.user.pk:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You can request a return only for your own order.")
        if order.status != Order.Status.DELIVERED:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"order": "A return can be requested only after the order is delivered."})
        order_item = serializer.validated_data.get("order_item")
        if order_item is not None and order_item.order_id != order.pk:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"order_item": "The selected item must belong to the selected order."})
        active_statuses = [
            ReturnRequest.Status.REQUESTED,
            ReturnRequest.Status.APPROVED,
            ReturnRequest.Status.COLLECTED,
            ReturnRequest.Status.RECEIVED,
            ReturnRequest.Status.REFUNDED,
        ]
        active = ReturnRequest.objects.select_for_update().filter(order=order, status__in=active_statuses)
        if order_item is None:
            conflict = active.exists()
        else:
            from django.db.models import Q
            conflict = active.filter(Q(order_item=order_item) | Q(order_item__isnull=True)).exists()
        if conflict:
            from rest_framework.exceptions import ValidationError
            detail = "An active return request already exists for this order item." if order_item is not None else "An active return request already exists for this order."
            raise ValidationError({"order_item" if order_item is not None else "order": detail})
        return_request = serializer.save(user=self.request.user)
        ReturnRequestEvent.objects.create(
            return_request=return_request, from_status="",
            to_status=ReturnRequest.Status.REQUESTED, actor=self.request.user,
            action="customer_submitted", note="Customer submitted a return request.",
        )
        create_notification(
            self.request.user, "Return request received",
            f"Your return request for order #{order.pk} has been submitted for review.",
            notification_type="order", related_id=return_request.pk, related_type="return_request",
        )

    @action(detail=True, methods=["post"], permission_classes=[ETGShoppingSupervisorPermission])
    @transaction.atomic
    def review(self, request, pk=None):
        from django.utils import timezone
        from notifications.services import create_notification
        return_request = self.get_object()
        return_request = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
        raw_decision = request.data.get("decision", "")
        raw_note = request.data.get("staff_note", "")
        if not isinstance(raw_decision, str) or not isinstance(raw_note, str):
            return Response({"detail": "decision and staff_note must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if any(ord(char) < 32 and ord(char) != 9 for value in (raw_decision, raw_note) for char in value) or any(ord(char) == 127 for value in (raw_decision, raw_note) for char in value):
            return Response({"detail": "decision and staff_note cannot contain control characters."}, status=status.HTTP_400_BAD_REQUEST)
        decision = raw_decision.strip().lower()
        note = raw_note.strip()
        if return_request.status != ReturnRequest.Status.REQUESTED:
            return Response({"detail": "Only requested returns can be reviewed."}, status=status.HTTP_409_CONFLICT)
        if decision not in {"approve", "reject"}:
            return Response({"detail": "decision must be approve or reject."}, status=status.HTTP_400_BAD_REQUEST)
        if decision == "reject" and len(note) < 5:
            return Response({"detail": "A rejection explanation of at least five characters is required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(note) > 3000:
            return Response({"detail": "staff_note cannot exceed 3000 characters."}, status=status.HTTP_400_BAD_REQUEST)
        previous_status = return_request.status
        return_request.status = ReturnRequest.Status.APPROVED if decision == "approve" else ReturnRequest.Status.REJECTED
        return_request.staff_note = note
        return_request.reviewed_by = request.user
        return_request.reviewed_at = timezone.now()
        return_request.save(update_fields=["status", "staff_note", "reviewed_by", "reviewed_at", "updated_at"])
        ReturnRequestEvent.objects.create(
            return_request=return_request, from_status=previous_status,
            to_status=return_request.status, actor=request.user,
            action="staff_review", note=note,
        )
        create_notification(
            return_request.user,
            "Return request approved" if decision == "approve" else "Return request declined",
            f"Your return request for order #{return_request.order_id} was {'approved' if decision == 'approve' else 'rejected'}. {note}".strip(),
            notification_type="order", related_id=return_request.pk, related_type="return_request",
        )
        return Response(self.get_serializer(return_request).data)

    @action(detail=True, methods=["post"], url_path="mark-collected", permission_classes=[ETGReturnOperationsPermission])
    @transaction.atomic
    def mark_collected(self, request, pk=None):
        from django.utils import timezone
        from notifications.services import create_notification
        return_request = self.get_object()
        return_request = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
        raw_note = request.data.get("staff_note", "")
        if not isinstance(raw_note, str):
            return Response({"detail": "staff_note must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if any(ord(char) < 32 and ord(char) != 9 for char in raw_note) or any(ord(char) == 127 for char in raw_note):
            return Response({"detail": "staff_note cannot contain control characters."}, status=status.HTTP_400_BAD_REQUEST)
        note = raw_note.strip()
        if return_request.status != ReturnRequest.Status.APPROVED:
            return Response({"detail": "Only approved returns can be marked collected."}, status=status.HTTP_409_CONFLICT)
        if len(note) < 5 or len(note) > 3000:
            return Response({"detail": "A collection note of 5 to 3000 characters is required."}, status=status.HTTP_400_BAD_REQUEST)
        previous_status = return_request.status
        return_request.status = ReturnRequest.Status.COLLECTED
        return_request.collected_by = request.user
        return_request.collected_at = timezone.now()
        return_request.staff_note = note
        return_request.save(update_fields=["status", "collected_by", "collected_at", "staff_note", "updated_at"])
        ReturnRequestEvent.objects.create(
            return_request=return_request, from_status=previous_status,
            to_status=return_request.status, actor=request.user,
            action="collection_recorded", note=note,
        )
        create_notification(
            return_request.user, "Returned item collected",
            f"The return for order #{return_request.order_id} has been collected.",
            notification_type="order", related_id=return_request.pk, related_type="return_request",
        )
        return Response(self.get_serializer(return_request).data)

    @action(detail=True, methods=["post"], url_path="mark-received", permission_classes=[ETGReturnOperationsPermission])
    @transaction.atomic
    def mark_received(self, request, pk=None):
        from django.utils import timezone
        from notifications.services import create_notification
        return_request = self.get_object()
        return_request = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
        raw_note = request.data.get("inspection_note", "")
        if not isinstance(raw_note, str):
            return Response({"detail": "inspection_note must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if any(ord(char) < 32 and ord(char) != 9 for char in raw_note) or any(ord(char) == 127 for char in raw_note):
            return Response({"detail": "inspection_note cannot contain control characters."}, status=status.HTTP_400_BAD_REQUEST)
        note = raw_note.strip()
        if return_request.status != ReturnRequest.Status.COLLECTED:
            return Response({"detail": "Only collected returns can be received and inspected."}, status=status.HTTP_409_CONFLICT)
        if len(note) < 5 or len(note) > 3000:
            return Response({"detail": "An inspection note of 5 to 3000 characters is required."}, status=status.HTTP_400_BAD_REQUEST)
        previous_status = return_request.status
        return_request.status = ReturnRequest.Status.RECEIVED
        return_request.received_by = request.user
        return_request.received_at = timezone.now()
        return_request.staff_note = (return_request.staff_note + "\\nInspection: " + note).strip()
        return_request.save(update_fields=["status", "received_by", "received_at", "staff_note", "updated_at"])
        ReturnRequestEvent.objects.create(
            return_request=return_request, from_status=previous_status,
            to_status=return_request.status, actor=request.user,
            action="inspection_recorded", note=note,
        )
        create_notification(
            return_request.user, "Returned item received",
            f"The return for order #{return_request.order_id} has been received and inspected. Any refund is handled separately after finance/provider verification.",
            notification_type="order", related_id=return_request.pk, related_type="return_request",
        )
        return Response(self.get_serializer(return_request).data)


    @action(detail=True, methods=["post"], url_path="stock-disposition", permission_classes=[ETGShoppingSupervisorPermission])
    @transaction.atomic
    def stock_disposition(self, request, pk=None):
        """Record a one-time inspected disposition; only resalable goods increase stock."""
        import uuid
        from django.db import IntegrityError
        from notifications.services import create_notification
        from catalog.models import Product, StockMovement
        from .models import ReturnStockDisposition

        return_request = ReturnRequest.objects.select_for_update().select_related(
            "order_item", "received_by", "reviewed_by", "user"
        ).filter(pk=pk).first()
        if return_request is None:
            return Response({"detail": "Return request not found."}, status=status.HTTP_404_NOT_FOUND)

        raw_decision = request.data.get("decision", "")
        if not isinstance(raw_decision, str):
            return Response({"detail": "decision must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if any(ord(char) < 32 and ord(char) != 9 for char in raw_decision) or any(ord(char) == 127 for char in raw_decision):
            return Response({"detail": "decision cannot contain control characters."}, status=status.HTTP_400_BAD_REQUEST)
        decision = raw_decision.strip().lower()
        quantity = request.data.get("quantity")
        condition_notes = request.data.get("condition_notes")
        review_note = request.data.get("review_note")
        if decision not in ReturnStockDisposition.Decision.values:
            return Response({"detail": "decision must be resalable, damaged, or not_restockable."}, status=status.HTTP_400_BAD_REQUEST)
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            return Response({"detail": "quantity must be a positive whole number."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(condition_notes, str) or not 5 <= len(condition_notes.strip()) <= 2000:
            return Response({"detail": "condition_notes must contain 5 to 2000 characters of plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(review_note, str) or not 5 <= len(review_note.strip()) <= 500:
            return Response({"detail": "review_note must contain 5 to 500 characters of plain text."}, status=status.HTTP_400_BAD_REQUEST)
        for value in (condition_notes, review_note):
            if any(ord(char) < 32 and ord(char) != 9 for char in value) or any(ord(char) == 127 for char in value):
                return Response({"detail": "condition_notes and review_note cannot contain control characters."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
        except (TypeError, ValueError, AttributeError):
            return Response({"detail": "A valid UUID Idempotency-Key header is required."}, status=status.HTTP_400_BAD_REQUEST)

        existing = ReturnStockDisposition.objects.filter(idempotency_key=key).first()
        if existing:
            same = (
                existing.return_request_id == return_request.pk
                and existing.decision == decision
                and existing.quantity == quantity
                and existing.condition_notes == condition_notes.strip()
                and existing.review_note == review_note.strip()
            )
            if not same:
                return Response({"detail": "This idempotency key was already used for different disposition evidence."}, status=status.HTTP_409_CONFLICT)
            return Response(self._disposition_payload(existing), status=status.HTTP_200_OK)

        if return_request.status != ReturnRequest.Status.RECEIVED:
            return Response({"detail": "The return must be received before stock disposition."}, status=status.HTTP_409_CONFLICT)
        if return_request.order_item_id is None:
            return Response({"detail": "This return has no specific order item. Item-level reconciliation is required; stock cannot be restocked."}, status=status.HTTP_409_CONFLICT)
        if return_request.received_by_id is None:
            return Response({"detail": "A recorded receiving inspector is required before disposition."}, status=status.HTTP_409_CONFLICT)
        if return_request.received_by_id == request.user.pk:
            return Response({"detail": "The receiving inspector cannot approve their own stock disposition."}, status=status.HTTP_403_FORBIDDEN)
        if return_request.reviewed_by_id == request.user.pk:
            return Response({"detail": "The original return-request reviewer cannot approve the stock disposition."}, status=status.HTTP_403_FORBIDDEN)
        from orders.models import OrderItem
        from django.db.models import Sum
        order_item = OrderItem.objects.select_for_update().get(pk=return_request.order_item_id)
        if order_item.order_id != return_request.order_id:
            return Response({"detail": "The return item does not belong to the return order."}, status=status.HTTP_409_CONFLICT)
        previously_disposed = ReturnStockDisposition.objects.filter(
            return_request__order_item=order_item
        ).exclude(return_request=return_request).aggregate(total=Sum("quantity"))["total"] or 0
        if previously_disposed + quantity > order_item.quantity:
            return Response({"detail": "Cumulative disposition quantity cannot exceed the ordered item quantity."}, status=status.HTTP_400_BAD_REQUEST)
        if ReturnStockDisposition.objects.filter(return_request=return_request).exists():
            return Response({"detail": "A stock disposition has already been recorded for this return."}, status=status.HTTP_409_CONFLICT)

        product = Product.objects.select_for_update().get(pk=order_item.product_id)
        before = product.stock_quantity
        try:
            with transaction.atomic():
                row = ReturnStockDisposition.objects.create(
                    return_request=return_request,
                    decision=decision,
                    quantity=quantity,
                    condition_notes=condition_notes.strip(),
                    inspected_by=return_request.received_by,
                    reviewed_by=request.user,
                    review_note=review_note.strip(),
                    idempotency_key=key,
                )
        except IntegrityError:
            existing = ReturnStockDisposition.objects.filter(idempotency_key=key).first()
            if existing and (
                existing.return_request_id == return_request.pk
                and existing.decision == decision
                and existing.quantity == quantity
                and existing.condition_notes == condition_notes.strip()
                and existing.review_note == review_note.strip()
            ):
                return Response(self._disposition_payload(existing), status=status.HTTP_200_OK)
            return Response({"detail": "A disposition already exists or the idempotency key conflicts. Refresh the return before retrying."}, status=status.HTTP_409_CONFLICT)

        if decision == ReturnStockDisposition.Decision.RESALABLE:
            after = before + quantity
            product.stock_quantity = after
            product.save(update_fields=["stock_quantity", "updated_at"])
            StockMovement.objects.create(
                product=product,
                actor=request.user,
                quantity_delta=quantity,
                quantity_before=before,
                quantity_after=after,
                reason=f"Supervisor-approved resalable return #{return_request.pk}: {condition_notes.strip()[:220]}",
                movement_type=StockMovement.MovementType.RETURN_RESTOCK,
                source_reference=f"return_disposition:{row.pk}",
                idempotency_key=key,
            )

        ReturnRequestEvent.objects.create(
            return_request=return_request,
            from_status=ReturnRequest.Status.RECEIVED,
            to_status=ReturnRequest.Status.RECEIVED,
            actor=request.user,
            action="stock_disposition",
            note=f"{decision}; quantity={quantity}; {review_note.strip()}",
        )
        create_notification(
            return_request.user,
            "Returned item inspection completed",
            f"Your return for order #{return_request.order_id} was inspected. Stock disposition: {decision.replace('_', ' ')}. Refund handling is separate.",
            notification_type="order",
            related_id=return_request.pk,
            related_type="return_request",
        )
        return Response(self._disposition_payload(row), status=status.HTTP_201_CREATED)

    @staticmethod
    def _disposition_payload(row):
        return {
            "disposition_id": row.pk,
            "return_request_id": row.return_request_id,
            "decision": row.decision,
            "quantity": row.quantity,
            "inspected_by": row.inspected_by_id,
            "reviewed_by": row.reviewed_by_id,
            "created_at": row.created_at,
            "stock_changed": row.decision == ReturnStockDisposition.Decision.RESALABLE,
            "detail": "Only approved resalable goods are added to available stock. Damaged and non-restockable goods do not increase stock.",
        }


class PublicTrackingViewSet(viewsets.ViewSet):
    permission_classes = [permissions.AllowAny]

    @action(detail=False, methods=["get"], url_path=r"track/(?P<tracking_number>[^/.]+)")
    def track(self, request, tracking_number=None):
        try:
            shipment = Shipment.objects.get(tracking_number=tracking_number)
        except Shipment.DoesNotExist:
            return Response({"detail": "Tracking number not found."}, status=status.HTTP_404_NOT_FOUND)

        # Public tracking is intentionally coarse: never expose customer
        # addresses, delivery coordinates, or raw location notes to anyone
        # holding a tracking number.
        public_events = [
            {
                "event_type": event.event_type,
                "title": event.title,
                "timestamp": event.timestamp,
            }
            for event in shipment.events.all()[:10]
        ]
        return Response({
            "tracking_number": shipment.tracking_number,
            "status": shipment.status,
            "status_display": shipment.get_status_display(),
            "carrier": shipment.carrier,
            "estimated_delivery": shipment.estimated_delivery,
            "last_location_update": shipment.last_location_update,
            "events": public_events,
        })


class SellerItemFulfilmentViewSet(viewsets.ReadOnlyModelViewSet):
    """Seller-only item preparation queue; customer addresses and GPS are excluded."""
    from .serializers import SellerItemFulfilmentSerializer
    serializer_class = SellerItemFulfilmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        from .models import SellerItemFulfilment
        user = self.request.user
        queryset = SellerItemFulfilment.objects.select_related(
            "seller", "order_item__order", "order_item__product"
        ).prefetch_related("events__actor")
        if not user.is_active:
            return queryset.none()
        if user.is_staff and has_division_access(user, "shopping", "viewer"):
            return queryset
        try:
            seller = user.seller_profile
        except Exception:
            return queryset.none()
        return queryset.filter(seller=seller)

    @action(detail=True, methods=["post"], url_path="transition")
    @transaction.atomic
    def transition(self, request, pk=None):
        from .services import transition_seller_item_fulfilment
        from .models import SellerItemFulfilment
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        if request.user.is_staff:
            return Response({"detail": "Staff shipment control remains separate from seller item preparation."}, status=status.HTTP_403_FORBIDDEN)
        try:
            seller = request.user.seller_profile
        except Exception:
            return Response({"detail": "A seller profile is required."}, status=status.HTTP_403_FORBIDDEN)
        # Resolve through the seller-scoped queryset first so another seller's
        # item is indistinguishable from a missing item (404).
        self.get_object()
        new_status = request.data.get("status")
        note = request.data.get("note", "")
        if not isinstance(new_status, str):
            return Response({"detail": "status must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(note, str) or len(note) > 500 or any(ord(char) < 32 and ord(char) != 9 for char in note) or any(ord(char) == 127 for char in note):
            return Response({"detail": "note must be plain text, no longer than 500 characters, and contain no control characters."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            fulfilment = transition_seller_item_fulfilment(
                fulfilment_id=pk, seller=seller, new_status=new_status,
                actor=request.user, note=note,
            )
        except SellerItemFulfilment.DoesNotExist:
            return Response({"detail": "Fulfilment item not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError:
            return Response({"detail": "The fulfilment status cannot be changed from its current state."}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(fulfilment).data)


from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render


@login_required
@user_passes_test(lambda user: user.is_staff and has_division_access(user, "logistics", "supervisor"))
def shipment_verification_console(request):
    """Logistics supervisor QR scanner and shipment OTP verification console."""
    return render(request, "shipping/verification_console.html")

@login_required
def driver_operations_portal(request):
    if not FleetDriver.objects.filter(user=request.user, active=True, partner__active=True).exists():
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden("This account is not linked to an active ETG driver profile.")
    return render(request, "shipping/driver_portal.html")


class DeliveryPartnerApplicationView(APIView):
    """Authenticated delivery-partner self-registration and private status view."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from .models import DeliveryPartnerApplication
        from .serializers import DeliveryPartnerApplicationSerializer
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        application = DeliveryPartnerApplication.objects.filter(user=request.user).first()
        if not application:
            return Response({"detail": "No delivery partner application has been submitted."}, status=status.HTTP_404_NOT_FOUND)
        return Response(DeliveryPartnerApplicationSerializer(application).data)

    def post(self, request):
        from .models import DeliveryPartnerApplication
        from .serializers import DeliveryPartnerApplicationSerializer
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        serializer = DeliveryPartnerApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if DeliveryPartnerApplication.objects.filter(user=request.user).exists():
            return Response({"detail": "An application already exists for this account. Contact ETG Logistics for assistance."}, status=status.HTTP_409_CONFLICT)
        application = serializer.save(user=request.user)
        return Response(DeliveryPartnerApplicationSerializer(application).data, status=status.HTTP_201_CREATED)


class DeliveryPartnerApplicationReviewView(APIView):
    """Group Owner-only application decision; approval never activates payouts."""
    permission_classes = [permissions.IsAdminUser]

    @transaction.atomic
    def post(self, request, application_id):
        from .models import DeliveryPartnerApplication
        if not request.user.is_active or not request.user.is_superuser:
            return Response({"detail": "Only the active Group Owner can approve delivery partner applications in this release."}, status=status.HTTP_403_FORBIDDEN)
        application = DeliveryPartnerApplication.objects.select_for_update().filter(pk=application_id).first()
        if application is None:
            return Response({"detail": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        if application.status != DeliveryPartnerApplication.Status.PENDING:
            return Response({"detail": "Only pending applications can be reviewed."}, status=status.HTTP_409_CONFLICT)
        raw_decision = request.data.get("decision", "")
        raw_note = request.data.get("note", "")
        if not isinstance(raw_decision, str) or not isinstance(raw_note, str):
            return Response({"detail": "decision and note must be plain text."}, status=status.HTTP_400_BAD_REQUEST)
        if any(ord(char) < 32 and ord(char) != 9 for value in (raw_decision, raw_note) for char in value) or any(ord(char) == 127 for value in (raw_decision, raw_note) for char in value):
            return Response({"detail": "decision and note cannot contain control characters."}, status=status.HTTP_400_BAD_REQUEST)
        decision = raw_decision.strip().lower()
        note = raw_note.strip()
        if len(note) > 1000:
            return Response({"detail": "note cannot exceed 1000 characters."}, status=status.HTTP_400_BAD_REQUEST)
        if decision not in {"approve", "reject"}:
            return Response({"detail": "decision must be approve or reject."}, status=status.HTTP_400_BAD_REQUEST)
        if decision == "reject" and len(note) < 5:
            return Response({"detail": "Provide a reason of at least five characters when rejecting."}, status=status.HTTP_400_BAD_REQUEST)
        application.status = DeliveryPartnerApplication.Status.APPROVED if decision == "approve" else DeliveryPartnerApplication.Status.REJECTED
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.review_note = note[:1000]
        application.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note"])
        LogEntry.objects.log_action(user_id=request.user.pk, content_type_id=ContentType.objects.get_for_model(application).pk, object_id=application.pk, object_repr=str(application)[:200], action_flag=CHANGE, change_message=f"Delivery partner application {decision}: {note[:500]}")
        from .serializers import DeliveryPartnerApplicationSerializer
        return Response(DeliveryPartnerApplicationSerializer(application).data)


class ManualDeliveryAssessmentCreateView(APIView):
    """Customer requests a fee-only assessment for a saved manual address."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from .models import ManualDeliveryAssessment
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        assessments = ManualDeliveryAssessment.objects.filter(
            customer=request.user
        ).select_related("seller", "delivery_location").prefetch_related("events")
        return Response([
            {
                "assessment_id": item.pk,
                "seller_id": item.seller_id,
                "seller_name": item.seller.store_name,
                "delivery_location_id": item.delivery_location_id,
                "address": item.address_snapshot,
                "status": item.status,
                "currency": item.currency_snapshot or None,
                "delivery_fee": str(item.fee_snapshot) if item.fee_snapshot is not None else None,
                "decision_note": item.decision_note,
                "expires_at": item.expires_at.isoformat() if item.expires_at else None,
                "accepted": item.accepted_at is not None,
                "created_at": item.created_at.isoformat(),
                "events": [
                    {"action": event.action, "detail": event.detail, "created_at": event.created_at.isoformat()}
                    for event in item.events.all()
                ],
            }
            for item in assessments
        ])

    def post(self, request):
        from sellers.models import SellerProfile
        from .models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        seller_id = request.data.get("seller_id")
        location_id = request.data.get("delivery_location_id")
        def valid_identifier(value):
            if isinstance(value, bool):
                return False
            if isinstance(value, int):
                return value > 0
            return isinstance(value, str) and value.isascii() and value.isdigit() and int(value) > 0
        if not valid_identifier(seller_id) or not valid_identifier(location_id):
            return Response({"detail": "seller_id and delivery_location_id must be positive integer identifiers."}, status=400)
        seller = SellerProfile.objects.filter(pk=seller_id, status=SellerProfile.Status.VERIFIED).first()
        location = CustomerDeliveryLocation.objects.filter(pk=location_id, user=request.user).first()
        if not seller or not location:
            return Response({"detail": "Verified seller or your saved delivery location was not found."}, status=404)
        if not location.address.strip():
            return Response({"detail": "A manual delivery address is required."}, status=400)
        if location.latitude is not None or location.longitude is not None:
            return Response({"detail": "This request is for manual-address locations without GPS coordinates."}, status=400)
        assessment = ManualDeliveryAssessment.objects.create(
            customer=request.user, seller=seller, delivery_location=location,
            address_snapshot=location.address.strip(),
        )
        ManualDeliveryAssessmentEvent.objects.create(
            assessment=assessment, actor=request.user, action="requested",
            detail="Customer requested manual-address delivery assessment.",
        )
        return Response({
            "assessment_id": assessment.pk, "status": assessment.status,
            "message": "Request submitted. No delivery distance or fee has been confirmed.",
        }, status=201)


class ManualDeliveryAssessmentReviewView(APIView):
    """Logistics supervisor queue and decisions using owner-configured tariff fees."""
    permission_classes = [ETGLogisticsSupervisorPermission]

    def get(self, request):
        from .models import ManualDeliveryAssessment
        pending = ManualDeliveryAssessment.objects.filter(
            status=ManualDeliveryAssessment.Status.PENDING
        ).select_related("seller", "delivery_location", "customer").order_by("created_at", "pk")
        return Response([
            {
                "assessment_id": item.pk,
                "seller_id": item.seller_id,
                "seller_name": item.seller.store_name,
                "delivery_location_id": item.delivery_location_id,
                "address": item.address_snapshot,
                "requested_at": item.created_at.isoformat(),
            }
            for item in pending
        ])

    @transaction.atomic
    def post(self, request, assessment_id):
        from .models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        from .quotes import select_delivery_tariff
        assessment = ManualDeliveryAssessment.objects.select_for_update().select_related(
            "seller", "delivery_location"
        ).filter(pk=assessment_id).first()
        if assessment is None:
            return Response({"detail": "Assessment not found."}, status=404)
        if assessment.status != ManualDeliveryAssessment.Status.PENDING:
            return Response({"detail": "Only pending assessments can be reviewed."}, status=409)
        raw_decision = request.data.get("decision", "")
        raw_note = request.data.get("note", "")
        if not isinstance(raw_decision, str) or not isinstance(raw_note, str):
            return Response({"detail": "decision and note must be plain text."}, status=400)
        decision = raw_decision.strip().lower()
        note = raw_note.strip()
        if len(note) > 1000:
            return Response({"detail": "note cannot exceed 1000 characters."}, status=400)
        if any(ord(char) < 32 and ord(char) != 9 for value in (decision, note) for char in value) or any(ord(char) == 127 for value in (decision, note) for char in value):
            return Response({"detail": "decision and note cannot contain control characters."}, status=400)
        if decision not in {"approve", "reject"}:
            return Response({"detail": "decision must be approve or reject."}, status=400)
        if len(note) < 5:
            return Response({"detail": "Provide a review note of at least 5 characters."}, status=400)
        assessment.reviewed_by = request.user
        assessment.reviewed_at = timezone.now()
        assessment.decision_note = note
        if decision == "approve":
            from .distance import DistanceQuoteError
            try:
                tariff = select_delivery_tariff(seller=assessment.seller)
            except DistanceQuoteError:
                return Response({"detail": "A delivery tariff could not be calculated for this seller."}, status=409)
            if tariff.manual_address_fee is None:
                return Response({"detail": "No owner-configured manual-address fee is active for this seller."}, status=409)
            assessment.tariff = tariff
            assessment.currency_snapshot = tariff.currency
            assessment.fee_snapshot = tariff.manual_address_fee
            assessment.status = ManualDeliveryAssessment.Status.APPROVED
            assessment.expires_at = timezone.now() + timedelta(minutes=30)
            event_action = "approved"
        else:
            assessment.status = ManualDeliveryAssessment.Status.REJECTED
            event_action = "rejected"
        assessment.save()
        ManualDeliveryAssessmentEvent.objects.create(
            assessment=assessment, actor=request.user, action=event_action, detail=note,
        )
        return Response({
            "assessment_id": assessment.pk, "status": assessment.status,
            "currency": assessment.currency_snapshot or None,
            "delivery_fee": str(assessment.fee_snapshot) if assessment.fee_snapshot is not None else None,
            "expires_at": assessment.expires_at.isoformat() if assessment.expires_at else None,
        })


class ManualDeliveryAssessmentAcceptView(APIView):
    """Customer accepts the reviewed fee; this still does not place an order."""
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, assessment_id):
        from .models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        assessment = ManualDeliveryAssessment.objects.select_for_update().filter(
            pk=assessment_id, customer=request.user
        ).first()
        if assessment is None:
            return Response({"detail": "Assessment not found."}, status=404)
        if assessment.status != ManualDeliveryAssessment.Status.APPROVED:
            return Response({"detail": "Only an approved assessment can be accepted."}, status=409)
        if not assessment.expires_at or assessment.expires_at <= timezone.now():
            return Response({"detail": "This assessment has expired. Request a new assessment."}, status=409)
        if assessment.accepted_at:
            return Response({"detail": "This assessment has already been accepted."}, status=409)
        assessment.accepted_at = timezone.now()
        assessment.save(update_fields=["accepted_at"])
        ManualDeliveryAssessmentEvent.objects.create(
            assessment=assessment, actor=request.user, action="accepted",
            detail="Customer accepted the assessed delivery fee.",
        )
        return Response({
            "assessment_id": assessment.pk, "status": assessment.status,
            "accepted": True, "currency": assessment.currency_snapshot,
            "delivery_fee": str(assessment.fee_snapshot),
            "message": "Fee accepted and recorded. This has not placed an order or initiated payment.",
        })


class ManualDeliveryAssessmentCancelView(APIView):
    """Customer may withdraw an unconsumed assessment request."""
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, assessment_id):
        from .models import ManualDeliveryAssessment, ManualDeliveryAssessmentEvent
        if not request.user.is_active:
            return Response({"detail": "An active account is required."}, status=status.HTTP_403_FORBIDDEN)
        assessment = ManualDeliveryAssessment.objects.select_for_update().filter(
            pk=assessment_id, customer=request.user
        ).first()
        if assessment is None:
            return Response({"detail": "Assessment not found."}, status=404)
        if assessment.status not in {
            ManualDeliveryAssessment.Status.PENDING,
            ManualDeliveryAssessment.Status.APPROVED,
        } or assessment.accepted_at is not None:
            return Response({"detail": "Only a pending or unaccepted approved assessment can be cancelled."}, status=409)
        assessment.status = ManualDeliveryAssessment.Status.CANCELLED
        assessment.save(update_fields=["status"])
        ManualDeliveryAssessmentEvent.objects.create(
            assessment=assessment, actor=request.user, action="cancelled",
            detail="Customer withdrew the manual delivery assessment request.",
        )
        return Response({"assessment_id": assessment.pk, "status": assessment.status})
