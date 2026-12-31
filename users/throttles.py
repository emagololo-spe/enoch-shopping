"""Endpoint-specific throttles for authentication and account verification.

These use Django REST Framework's configured cache backend. Production must use
a shared cache (for example Redis/Valkey) so limits apply across all workers.
"""


class ExplicitRateMixin:
    """Use each throttle's declared rate instead of requiring settings mapping."""

    def get_rate(self):
        return self.rate


from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle


class LoginRateThrottle(ExplicitRateMixin, AnonRateThrottle):
    scope = "login"
    rate = "5/minute"


class VerificationRequestRateThrottle(ExplicitRateMixin, UserRateThrottle):
    scope = "verification_request"
    rate = "3/hour"


class VerificationConfirmRateThrottle(ExplicitRateMixin, UserRateThrottle):
    scope = "verification_confirm"
    rate = "10/hour"


class CustomerQrRotationRateThrottle(ExplicitRateMixin, UserRateThrottle):
    scope = "customer_qr_rotation"
    rate = "5/hour"


class CustomerQrVerificationRateThrottle(ExplicitRateMixin, UserRateThrottle):
    scope = "customer_qr_verification"
    rate = "60/minute"


class RegisterRateThrottle(SimpleRateThrottle):
    """Limit public account creation attempts per client IP, including after login."""
    scope = "register"
    rate = "5/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class AgentGatewayRateThrottle(ExplicitRateMixin, UserRateThrottle):
    """Bound authenticated AI agent gateway requests per user."""

    scope = "agent_gateway"
    rate = "60/minute"
