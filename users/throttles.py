"""Endpoint-specific throttles for authentication and account verification.

These use Django REST Framework's configured cache backend. Production must use
a shared cache (for example Redis/Valkey) so limits apply across all workers.
"""
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"
    rate = "5/minute"


class VerificationRequestRateThrottle(UserRateThrottle):
    scope = "verification_request"
    rate = "3/hour"


class VerificationConfirmRateThrottle(UserRateThrottle):
    scope = "verification_confirm"
    rate = "10/hour"


class RegisterRateThrottle(AnonRateThrottle):
    """Limit public account creation attempts per client IP."""
    scope = "register"

    def get_rate(self):
        return "5/hour"
