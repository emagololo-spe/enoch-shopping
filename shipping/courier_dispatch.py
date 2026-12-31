"""Independent courier job publishing and acceptance APIs.

Open-board responses intentionally omit customer addresses and exact GPS pins.
Those details are returned only for a job accepted by the authenticated courier.
"""
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from users.access_control import has_division_access
from .models import CourierDispatchEvent, CourierDispatchJob, DeliveryPartnerApplication, FleetDriver, Shipment, ShipmentAssignment


def _is_logistics_supervisor(user):
    return bool(
        user.is_authenticated and user.is_active and user.is_staff
        and (user.is_superuser or has_division_access(user, "logistics", "supervisor"))
    )


def _job_summary(job):
    shipment = job.shipment
    return {
        "job_id": job.pk,
        "tracking_number": shipment.tracking_number,
        "shipment_status": shipment.status,
        "estimated_delivery": shipment.estimated_delivery,
        "opened_at": job.opened_at,
        "status": job.status,
    }


def _accepted_job_details(job):
    shipment = job.shipment
    return {
        **_job_summary(job),
        "accepted_at": job.accepted_at,
        "collection": {
            "address": shipment.origin_address,
            "latitude": shipment.origin_latitude,
            "longitude": shipment.origin_longitude,
        },
        "delivery": {
            "address": shipment.destination_address,
            "latitude": shipment.destination_latitude,
            "longitude": shipment.destination_longitude,
        },
        "location_note": "These exact location details are private and shown only to the courier assigned to this job.",
    }


class CourierJobBoardView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        application = DeliveryPartnerApplication.objects.filter(
            user=request.user, status=DeliveryPartnerApplication.Status.APPROVED
        ).first()
        if application is None or not request.user.is_active:
            return Response({"detail": "An approved, active delivery partner application is required."}, status=status.HTTP_403_FORBIDDEN)

        open_jobs = CourierDispatchJob.objects.filter(
            status=CourierDispatchJob.Status.OPEN,
            shipment__status__in=[Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP],
        ).select_related("shipment").order_by("opened_at")
        mine = CourierDispatchJob.objects.filter(
            accepted_by=application, status=CourierDispatchJob.Status.ACCEPTED
        ).select_related("shipment").order_by("-accepted_at")
        return Response({
            "open_jobs": [_job_summary(job) for job in open_jobs],
            "my_active_jobs": [_accepted_job_details(job) for job in mine],
            "privacy_note": "Customer addresses and exact GPS coordinates are never displayed in the open jobs list.",
        })


class CourierJobPublishView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not _is_logistics_supervisor(request.user):
            return Response({"detail": "A Group Owner or authorised Logistics supervisor is required."}, status=status.HTTP_403_FORBIDDEN)
        shipment_id = request.data.get("shipment_id")
        if isinstance(shipment_id, bool) or not (
            isinstance(shipment_id, int)
            or (isinstance(shipment_id, str) and shipment_id.strip().isascii() and shipment_id.strip().isdigit())
        ):
            return Response({"detail": "shipment_id must be a positive integer."}, status=status.HTTP_400_BAD_REQUEST)
        shipment_id = int(shipment_id)
        if shipment_id <= 0:
            return Response({"detail": "shipment_id must be a positive integer."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            shipment = Shipment.objects.select_for_update().filter(pk=shipment_id).first()
            if shipment is None:
                return Response({"detail": "Shipment not found."}, status=status.HTTP_404_NOT_FOUND)
            if shipment.status not in {Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP}:
                return Response({"detail": "Only processing or picked-up shipments can be offered to couriers."}, status=status.HTTP_409_CONFLICT)
            existing = CourierDispatchJob.objects.filter(shipment=shipment).first()
            if existing:
                return Response({"detail": "A courier job record already exists for this shipment.", "job_id": existing.pk, "status": existing.status}, status=status.HTTP_409_CONFLICT)
            if ShipmentAssignment.objects.filter(shipment=shipment, active=True).exists():
                return Response({"detail": "This shipment is already assigned through the fleet dispatch workflow."}, status=status.HTTP_409_CONFLICT)
            job = CourierDispatchJob.objects.create(shipment=shipment, opened_by=request.user)
            CourierDispatchEvent.objects.create(job=job, actor=request.user, action="opened", detail="Published to the approved independent courier pool.")
        return Response(_job_summary(job), status=status.HTTP_201_CREATED)


class CourierJobAcceptView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, job_id):
        application = DeliveryPartnerApplication.objects.select_for_update().filter(
            user=request.user, status=DeliveryPartnerApplication.Status.APPROVED
        ).first()
        if application is None or not request.user.is_active:
            return Response({"detail": "An approved, active delivery partner application is required."}, status=status.HTTP_403_FORBIDDEN)

        job = CourierDispatchJob.objects.select_for_update().select_related("shipment").filter(pk=job_id).first()
        if job is None:
            return Response({"detail": "Courier job not found."}, status=status.HTTP_404_NOT_FOUND)
        if job.status == CourierDispatchJob.Status.ACCEPTED:
            if job.accepted_by_id == application.pk:
                return Response(_accepted_job_details(job), status=status.HTTP_200_OK)
            return Response({"detail": "This job has already been accepted by another courier."}, status=status.HTTP_409_CONFLICT)
        if job.status != CourierDispatchJob.Status.OPEN:
            return Response({"detail": "This job is no longer available."}, status=status.HTTP_409_CONFLICT)
        if job.shipment.status not in {Shipment.Status.PROCESSING, Shipment.Status.PICKED_UP}:
            return Response({"detail": "The shipment is no longer eligible for courier acceptance."}, status=status.HTTP_409_CONFLICT)
        if ShipmentAssignment.objects.filter(shipment=job.shipment, active=True).exists():
            return Response({"detail": "This shipment is assigned through the fleet dispatch workflow."}, status=status.HTTP_409_CONFLICT)
        if FleetDriver.objects.filter(user=request.user, active=True, partner__active=True, assignments__active=True).exists():
            return Response({"detail": "This account already has an active fleet delivery assignment."}, status=status.HTTP_409_CONFLICT)
        if CourierDispatchJob.objects.filter(
            accepted_by=application, status=CourierDispatchJob.Status.ACCEPTED
        ).exclude(pk=job.pk).exists():
            return Response({"detail": "Complete or have your current active job released before accepting another."}, status=status.HTTP_409_CONFLICT)

        job.status = CourierDispatchJob.Status.ACCEPTED
        job.accepted_by = application
        job.accepted_at = timezone.now()
        try:
            # Use a savepoint so a uniqueness race does not poison the outer
            # transaction and turn this intended 409 into a server error.
            with transaction.atomic():
                job.save(update_fields=["status", "accepted_by", "accepted_at"])
        except IntegrityError:
            return Response({"detail": "The job or courier availability changed. Refresh the job board."}, status=status.HTTP_409_CONFLICT)
        CourierDispatchEvent.objects.create(
            job=job, actor=request.user, action="accepted",
            detail="Accepted by the approved independent delivery partner.",
        )
        return Response(_accepted_job_details(job), status=status.HTTP_200_OK)
