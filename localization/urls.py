from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import CountryViewSet, CurrencyRateViewSet, CountryMarketProfileViewSet
router = DefaultRouter()
router.register("countries", CountryViewSet, basename="country")
router.register("rates", CurrencyRateViewSet, basename="rate")
router.register("market-profiles", CountryMarketProfileViewSet, basename="market-profile")
urlpatterns = [path("", include(router.urls))]
