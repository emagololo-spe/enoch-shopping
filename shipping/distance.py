"""Road-distance lookup and deterministic delivery-fee calculations."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class DistanceQuoteError(ValueError):
    """Raised when a safe, billable delivery quote cannot be produced."""

    def __init__(self, message, *, unavailable=False):
        self.unavailable = bool(unavailable)
        super().__init__(message)


@dataclass(frozen=True)
class DeliveryRoute:
    distance_km: Decimal
    duration_seconds: int | None
    provider: str


def _decimal(value, field_name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise DistanceQuoteError(f"{field_name} must be a valid number.") from exc
    if not result.is_finite():
        raise DistanceQuoteError(f"{field_name} must be finite.")
    return result


def validate_coordinates(latitude, longitude, label="location"):
    latitude = _decimal(latitude, f"{label} latitude")
    longitude = _decimal(longitude, f"{label} longitude")
    if not Decimal("-90") <= latitude <= Decimal("90"):
        raise DistanceQuoteError(f"{label} latitude is outside the valid range.")
    if not Decimal("-180") <= longitude <= Decimal("180"):
        raise DistanceQuoteError(f"{label} longitude is outside the valid range.")
    return latitude, longitude


def get_road_route(origin, destination, *, timeout=None):
    """Return a road route from an explicitly configured OSRM-compatible API.

    Coordinates are (latitude, longitude); OSRM path order is longitude,latitude.
    Straight-line distance is never substituted for a billable road route.
    """
    origin_lat, origin_lon = validate_coordinates(*origin, label="origin")
    dest_lat, dest_lon = validate_coordinates(*destination, label="destination")
    base_url = os.getenv("ETG_ROUTING_API_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        raise DistanceQuoteError("Road routing is not configured.", unavailable=True)
    if not base_url.startswith("https://"):
        raise DistanceQuoteError("The routing service must use HTTPS.", unavailable=True)

    coordinates = f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
    url = f"{base_url}/route/v1/driving/{quote(coordinates, safe=',;')}?overview=false"
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "ETG-EnockShopping/1.0"})
    request_timeout = timeout if timeout is not None else int(os.getenv("ETG_ROUTING_TIMEOUT", "8"))
    try:
        with urlopen(request, timeout=request_timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DistanceQuoteError("The road-routing service could not provide a route.", unavailable=True) from exc

    if not isinstance(payload, dict) or payload.get("code") != "Ok":
        raise DistanceQuoteError("No drivable route was found for these locations.", unavailable=True)
    routes = payload.get("routes")
    if not isinstance(routes, list) or not routes or not isinstance(routes[0], dict):
        raise DistanceQuoteError("The routing service returned no usable route.", unavailable=True)

    metres = _decimal(routes[0].get("distance"), "route distance")
    if metres <= 0:
        raise DistanceQuoteError("The routing service returned an invalid route distance.", unavailable=True)
    duration_seconds = None
    if routes[0].get("duration") is not None:
        duration = _decimal(routes[0]["duration"], "route duration")
        if duration < 0:
            raise DistanceQuoteError("The routing service returned an invalid route duration.", unavailable=True)
        duration_seconds = int(duration)
    return DeliveryRoute(
        distance_km=(metres / Decimal("1000")).quantize(Decimal("0.001")),
        duration_seconds=duration_seconds,
        provider="osrm_compatible",
    )


def calculate_transport_fee(distance_km, rate_per_km, *, base_fee=Decimal("0"), minimum_fee=Decimal("0")):
    """Calculate a transparent fee rounded up to a whole currency unit.

    Pricing inputs must come from ETG policy, never from the customer request.
    Persist the returned distance, rate and fee as an order quote snapshot.
    """
    distance = _decimal(distance_km, "distance")
    rate = _decimal(rate_per_km, "rate per kilometre")
    base = _decimal(base_fee, "base fee")
    minimum = _decimal(minimum_fee, "minimum fee")
    if distance <= 0:
        raise DistanceQuoteError("A positive road distance is required.")
    if rate < 0 or base < 0 or minimum < 0:
        raise DistanceQuoteError("Delivery pricing values cannot be negative.")
    return max(minimum, base + distance * rate).quantize(Decimal("1"), rounding=ROUND_CEILING)
