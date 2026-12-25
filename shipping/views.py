from django.db import transaction
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import ShippingZone, Shipment, ShipmentLocation, ShipmentEvent, ReturnRequest
from .services import transition_shipment
from .serializers import (
    ShippingZoneSerializer,
    ShipmentSerializer,
    ShipmentLocationSerializer,
    ShipmentEventSerializer,
    ReturnRequestSerializer,
)


class ShippingZoneViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    queryset = ShippingZone.objects.filter(active=True)
    serializer_class = ShippingZoneSerializer


class ShipmentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ShipmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_staff:
            return Shipment.objects.all().prefetch_related("locations", "events")
        return Shipment.objects.filter(order__user=user).prefetch_related("locations", "events")

    @action(detail=True, methods=["post"], url_path="transition")
    @transaction.atomic
    def transition(self, request, pk=None):
        if not request.user.is_staff:
            return Response({"detail": "Only authorised staff can update fulfilment status."}, status=status.HTTP_403_FORBIDDEN)
        new_status = request.data.get("status")
        note = request.data.get("note", "")
        delivery_proof = request.data.get("delivery_proof")
        if not isinstance(note, str) or len(note) > 2000:
            return Response({"detail": "note must be text no longer than 2000 characters."}, status=status.HTTP_400_BAD_REQUEST)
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
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(ShipmentSerializer(shipment).data)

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

        if not request.user.is_staff:
            return Response({"detail": "Only admins can update shipment locations."}, status=status.HTTP_403_FORBIDDEN)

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

        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            return Response({"detail": "Latitude must be between -90 and 90 and longitude between -180 and 180."}, status=status.HTTP_400_BAD_REQUEST)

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
                if accuracy < 0:
                    raise ValueError
            except (TypeError, ValueError):
                return Response({"detail": "accuracy must be a non-negative number."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            accuracy = None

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
        )

        return Response({"shipment": ShipmentSerializer(shipment).data, "location": ShipmentLocationSerializer(location).data})


class ReturnRequestViewSet(viewsets.ModelViewSet):
    serializer_class = ReturnRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return ReturnRequest.objects.filter(user=self.request.user).order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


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
        if user.is_staff:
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
        if not isinstance(note, str) or len(note) > 500:
            return Response({"detail": "note must be text no longer than 500 characters."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            fulfilment = transition_seller_item_fulfilment(
                fulfilment_id=pk, seller=seller, new_status=new_status,
                actor=request.user, note=note,
            )
        except SellerItemFulfilment.DoesNotExist:
            return Response({"detail": "Fulfilment item not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(fulfilment).data)
