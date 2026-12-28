"""Courier earning accrual from authoritative delivered shipments."""
from django.db import models, transaction
from django.utils import timezone

from payments.models import Payment

from .models import (
    CourierDispatchJob, CourierEarning, CourierEarningEvent, CourierEarningRate,
    DeliveryPartnerApplication, Shipment, ShipmentAssignment,
)


def _fleet_transport_mode(vehicle_type):
    value = (vehicle_type or "").strip().lower().replace("-", " ").replace("_", " ")
    aliases = {
        "motorbike": "motorcycle",
        "motor cycle": "motorcycle",
        "bike": "bicycle",
        "pedestrian": "walking",
        "on foot": "walking",
    }
    value = aliases.get(value, value)
    for mode in CourierEarningRate.TransportMode.values:
        if value == mode or mode in value:
            return mode
    return value[:32] or "unclassified"


@transaction.atomic
def create_courier_earning_for_delivery(shipment_id, actor=None):
    """Create one earning snapshot after delivery proof; never initiates a transfer.

    Fleet assignment is resolved before the delivery service releases fleet resources.
    An earning is held when payment reconciliation or an approved rate is missing.
    """
    shipment = Shipment.objects.select_for_update().select_related("order").get(pk=shipment_id)
    existing = CourierEarning.objects.filter(shipment=shipment).first()
    if existing:
        return existing
    if shipment.status != Shipment.Status.DELIVERED:
        return None
    proof = getattr(shipment, "delivery_proof", None)
    if proof is None:
        return None

    assignment = ShipmentAssignment.objects.filter(
        shipment=shipment, active=True,
        driver__active=True, partner__active=True,
        driver__user__isnull=False, driver__user__is_active=True,
    ).select_related("driver__user", "vehicle").first()

    job = None
    if assignment is not None:
        courier_user = assignment.driver.user
        source_type = CourierEarning.SourceType.FLEET
        transport_mode = _fleet_transport_mode(assignment.vehicle.vehicle_type)
    else:
        job = CourierDispatchJob.objects.filter(
            shipment=shipment,
            status=CourierDispatchJob.Status.ACCEPTED,
            accepted_by__status=DeliveryPartnerApplication.Status.APPROVED,
            accepted_by__user__is_active=True,
        ).select_related("accepted_by__user").first()
        if job is None:
            return None
        courier_user = job.accepted_by.user
        source_type = CourierEarning.SourceType.INDEPENDENT
        transport_mode = job.accepted_by.transport_mode

    delivered_on = shipment.actual_delivery_date or timezone.localdate()
    rate = None
    if transport_mode in CourierEarningRate.TransportMode.values:
        rate = CourierEarningRate.objects.filter(
            transport_mode=transport_mode,
            currency=shipment.order.currency.upper(),
            is_active=True,
            effective_from__lte=delivered_on,
        ).filter(
            models.Q(effective_until__isnull=True) | models.Q(effective_until__gte=delivered_on)
        ).order_by("-effective_from", "-pk").first()

    payment = Payment.objects.filter(
        order=shipment.order,
        user=shipment.order.user,
        provider=shipment.order.payment_method,
        status=Payment.Status.SUCCEEDED,
        amount=shipment.order.total,
        currency__iexact=shipment.order.currency,
    ).first()
    hold_reasons = []
    if payment is None or not payment.reference.strip():
        hold_reasons.append("Exact order payment is not yet provider-confirmed and reconciled.")
    if rate is None:
        hold_reasons.append("No active independently approved courier rate matches the transport mode and order currency.")

    earning = CourierEarning.objects.create(
        shipment=shipment,
        courier_user=courier_user,
        source_type=source_type,
        fleet_assignment=assignment,
        dispatch_job=job,
        delivery_proof=proof,
        rate=rate,
        transport_mode=transport_mode,
        currency=rate.currency if rate else "",
        amount=rate.amount_per_delivery if rate else None,
        payment_reference=payment.reference if payment else "",
        payment_amount=payment.amount if payment else None,
        status=CourierEarning.Status.ON_HOLD if hold_reasons else CourierEarning.Status.PENDING_REVIEW,
        hold_reason=" ".join(hold_reasons),
    )
    CourierEarningEvent.objects.create(
        earning=earning,
        action="created_on_hold" if hold_reasons else "created_pending_review",
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        detail=(
            "Delivery earning recorded but held for reconciliation."
            if hold_reasons else
            "Delivery earning snapshot created; awaiting independent Finance review."
        ),
        metadata={
            "source_type": source_type,
            "transport_mode": transport_mode,
            "currency": earning.currency,
            "amount": str(earning.amount) if earning.amount is not None else "",
            "payment_reference_present": bool(earning.payment_reference),
        },
    )
    return earning
