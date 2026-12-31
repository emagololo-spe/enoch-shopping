import json
import os
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.test import SimpleTestCase

from .distance import DistanceQuoteError, calculate_transport_fee, get_road_route, validate_coordinates


class DistanceValidationTests(SimpleTestCase):
    def test_rejects_invalid_coordinates(self):
        with self.assertRaises(DistanceQuoteError):
            validate_coordinates(91, 32)

    def test_rejects_non_finite_coordinates(self):
        with self.assertRaises(DistanceQuoteError):
            validate_coordinates("NaN", 32)

    def test_missing_routing_configuration_fails_closed(self):
        with patch.dict(os.environ, {"ETG_ROUTING_API_BASE_URL": ""}):
            with self.assertRaisesMessage(DistanceQuoteError, "not configured"):
                get_road_route((0.5, 32.0), (0.6, 32.1))

    def test_insecure_routing_endpoint_is_rejected(self):
        with patch.dict(os.environ, {"ETG_ROUTING_API_BASE_URL": "http://routing.example"}):
            with self.assertRaisesMessage(DistanceQuoteError, "HTTPS"):
                get_road_route((0.5, 32.0), (0.6, 32.1))

    def test_reads_road_distance_and_duration(self):
        response = BytesIO(json.dumps({"code": "Ok", "routes": [{"distance": 12550, "duration": 1800}]}).encode())
        with patch.dict(os.environ, {"ETG_ROUTING_API_BASE_URL": "https://routing.example"}):
            with patch("shipping.distance.urlopen", return_value=response):
                route = get_road_route((0.5, 32.0), (0.6, 32.1))
        self.assertEqual(route.distance_km, Decimal("12.550"))
        self.assertEqual(route.duration_seconds, 1800)
        self.assertEqual(route.provider, "osrm_compatible")

    def test_no_route_is_not_replaced_with_straight_line_estimate(self):
        response = BytesIO(json.dumps({"code": "NoRoute", "routes": []}).encode())
        with patch.dict(os.environ, {"ETG_ROUTING_API_BASE_URL": "https://routing.example"}):
            with patch("shipping.distance.urlopen", return_value=response):
                with self.assertRaisesMessage(DistanceQuoteError, "No drivable route"):
                    get_road_route((0.5, 32.0), (0.6, 32.1))


class TransportFeeTests(SimpleTestCase):
    def test_calculates_distance_rate_and_base_fee(self):
        self.assertEqual(calculate_transport_fee("12.5", "1000", base_fee="500"), Decimal("13000"))

    def test_rounds_up_to_whole_currency_unit(self):
        self.assertEqual(calculate_transport_fee("1.001", "100"), Decimal("101"))

    def test_applies_minimum_fee(self):
        self.assertEqual(calculate_transport_fee("1", "100", minimum_fee="5000"), Decimal("5000"))

    def test_rejects_negative_policy_values(self):
        with self.assertRaises(DistanceQuoteError):
            calculate_transport_fee("5", "-100")
