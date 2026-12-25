from decimal import Decimal, InvalidOperation

from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Country, CurrencyRate, CountryMarketProfile
from .serializers import (
    CountrySerializer, CurrencyRateSerializer, CountryMarketProfileSerializer,
)


class CountryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Country.objects.filter(active=True).order_by("name")
    serializer_class = CountrySerializer


class CurrencyRateViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CurrencyRate.objects.all().order_by("-updated_at")
    serializer_class = CurrencyRateSerializer

    @action(detail=False, methods=["get"], url_path="convert")
    def convert(self, request):
        base = (request.query_params.get("base") or "").upper()
        quote = (request.query_params.get("quote") or "").upper()
        try:
            amount = Decimal(request.query_params.get("amount", ""))
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "Provide a valid decimal amount."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not amount.is_finite() or amount <= 0:
            return Response({"detail": "Amount must be a positive finite number."},
                            status=status.HTTP_400_BAD_REQUEST)
        if (not base or not quote or len(base) != 3 or len(quote) != 3
                or not base.isalpha() or not quote.isalpha()):
            return Response({"detail": "Use three-letter currency codes for base and quote."},
                            status=status.HTTP_400_BAD_REQUEST)
        if base == quote:
            return Response({
                "base": base, "quote": quote, "amount": str(amount),
                "converted": str(amount), "rate": "1",
            })
        rate = CurrencyRate.objects.filter(base=base, quote=quote).first()
        if not rate or rate.rate <= 0:
            return Response({"detail": "No valid configured exchange rate for this pair."},
                            status=status.HTTP_404_NOT_FOUND)
        converted = amount * rate.rate
        return Response({
            "base": base, "quote": quote, "amount": str(amount),
            "converted": str(converted), "rate": str(rate.rate),
        })


class CountryMarketProfileViewSet(viewsets.ModelViewSet):
    """Staff-only operational registry; creating a profile never activates a market."""
    queryset = CountryMarketProfile.objects.select_related("country", "reviewed_by").all()
    serializer_class = CountryMarketProfileSerializer
    permission_classes = [permissions.IsAdminUser]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def perform_update(self, serializer):
        profile = serializer.save(reviewed_by=self.request.user)
        profile.reviewed_at = timezone.now()
        profile.save(update_fields=["reviewed_by", "reviewed_at", "updated_at"])
