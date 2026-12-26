from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Country, CurrencyRate, CountryMarketProfile, TaxRule
from .serializers import (
    CountrySerializer, CurrencyRateSerializer, CountryMarketProfileSerializer, TaxRuleSerializer,
)


class CountryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    queryset = Country.objects.filter(active=True).order_by("name")
    serializer_class = CountrySerializer


class CurrencyRateViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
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
        now = timezone.now()
        rate = CurrencyRate.objects.filter(
            base=base,
            quote=quote,
            is_active=True,
            effective_at__lte=now,
        ).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        ).order_by("-effective_at", "-updated_at").first()
        if not rate:
            return Response({"detail": "No current valid configured exchange rate for this pair."},
                            status=status.HTTP_404_NOT_FOUND)
        converted = amount * rate.rate
        return Response({
            "base": base, "quote": quote, "amount": str(amount),
            "converted": str(converted), "rate": str(rate.rate),
            "source": rate.source, "source_reference": rate.source_reference,
            "effective_at": rate.effective_at.isoformat(), "expires_at": rate.expires_at.isoformat() if rate.expires_at else None,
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


class TaxRuleViewSet(viewsets.ReadOnlyModelViewSet):
    """Staff-only list of tax rules; creation and approval use controlled endpoints."""
    queryset = TaxRule.objects.select_related("country", "created_by", "approved_by").all()
    serializer_class = TaxRuleSerializer
    permission_classes = [permissions.IsAdminUser]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rule = serializer.save(created_by=request.user, status=TaxRule.Status.DRAFT)
        return Response(self.get_serializer(rule).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="approve")
    @transaction.atomic
    def approve(self, request, pk=None):
        rule = TaxRule.objects.select_for_update().get(pk=pk)
        if rule.status != TaxRule.Status.DRAFT:
            return Response({"detail": "Only draft tax rules can be approved."}, status=409)
        if rule.created_by_id == request.user.pk:
            return Response({"detail": "The rule creator cannot approve their own tax rule."}, status=400)
        rule.status = TaxRule.Status.APPROVED
        rule.approved_by = request.user
        rule.approved_at = timezone.now()
        rule.save()
        return Response(self.get_serializer(rule).data)
