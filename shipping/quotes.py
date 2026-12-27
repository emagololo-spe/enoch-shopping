"""Server-side delivery quote creation using verified pins and owner tariffs."""
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from sellers.models import SellerProfile

from .distance import DistanceQuoteError, calculate_transport_fee, get_road_route
from .models import CustomerDeliveryLocation, DeliveryQuote, DeliveryTariff


def select_delivery_tariff(*, seller, today=None):
    today = today or timezone.localdate()
    candidates = DeliveryTariff.objects.filter(
        active=True,
        currency=seller.default_currency,
        effective_from__lte=today,
    ).filter(
        Q(effective_until__isnull=True) | Q(effective_until__gte=today)
    ).select_related("zone").order_by("-effective_from", "-pk")

    # Prefer an exact country-zone tariff over the global fallback.
    matching_zone = [
        tariff for tariff in candidates
        if tariff.zone_id and seller.country_code in (tariff.zone.country_codes or [])
    ]
    if matching_zone:
        return matching_zone[0]
    global_tariffs = [tariff for tariff in candidates if tariff.zone_id is None]
    if global_tariffs:
        return global_tariffs[0]
    raise DistanceQuoteError("No active delivery tariff is configured for this seller's country and currency.")


def create_customer_delivery_quote(*, customer, seller_id, delivery_location_id, route_lookup=None):
    """Create a quote from database-owned coordinates; never accepts client prices or distances."""
    try:
        seller = SellerProfile.objects.get(pk=seller_id, status=SellerProfile.Status.VERIFIED)
    except (SellerProfile.DoesNotExist, ValueError, TypeError):
        raise DistanceQuoteError("The selected seller is not available for delivery quotes.")

    if (
        not seller.store_location_verified
        or seller.store_latitude is None
        or seller.store_longitude is None
        or not seller.store_address.strip()
    ):
        raise DistanceQuoteError("The seller's collection point has not been verified by ETG.")

    try:
        location = CustomerDeliveryLocation.objects.get(
            pk=delivery_location_id, user=customer
        )
    except (CustomerDeliveryLocation.DoesNotExist, ValueError, TypeError):
        raise DistanceQuoteError("The selected delivery location was not found.")

    if (
        not location.gps_consent
        or not location.gps_consent_at
        or location.latitude is None
        or location.longitude is None
    ):
        raise DistanceQuoteError("A saved delivery pin with recorded GPS consent is required for automatic distance pricing.")

    tariff = select_delivery_tariff(seller=seller)
    route_lookup = route_lookup or get_road_route
    route = route_lookup(
        (seller.store_latitude, seller.store_longitude),
        (location.latitude, location.longitude),
    )
    if route.distance_km > tariff.max_service_distance_km:
        raise DistanceQuoteError("This delivery location is outside the tariff's service-distance limit.")

    fee = calculate_transport_fee(
        route.distance_km,
        tariff.rate_per_km,
        base_fee=tariff.base_fee,
        minimum_fee=tariff.minimum_fee,
    )
    quote = DeliveryQuote.objects.create(
        customer=customer,
        seller=seller,
        delivery_location=location,
        tariff=tariff,
        origin_latitude=seller.store_latitude,
        origin_longitude=seller.store_longitude,
        destination_latitude=location.latitude,
        destination_longitude=location.longitude,
        distance_km=route.distance_km,
        duration_seconds=route.duration_seconds,
        currency=tariff.currency,
        base_fee_snapshot=tariff.base_fee,
        rate_per_km_snapshot=tariff.rate_per_km,
        minimum_fee_snapshot=tariff.minimum_fee,
        fee=fee,
        routing_provider=route.provider,
        expires_at=timezone.now() + timedelta(minutes=15),
    )
    return quote
