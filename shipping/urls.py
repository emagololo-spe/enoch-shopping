from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CustomerDeliveryQuoteCreateView, CustomerDeliveryLocationViewSet, ShippingZoneViewSet, ShipmentViewSet, ReturnRequestViewSet, PublicTrackingViewSet, SellerItemFulfilmentViewSet

router = DefaultRouter()
router.register(r"delivery-locations", CustomerDeliveryLocationViewSet, basename="customer-delivery-location")
router.register(r"zones", ShippingZoneViewSet, basename="shipping-zone")
router.register(r"shipments", ShipmentViewSet, basename="shipment")
router.register(r"returns", ReturnRequestViewSet, basename="return-request")
router.register(r"public", PublicTrackingViewSet, basename="public-tracking")
router.register(r"seller-fulfilments", SellerItemFulfilmentViewSet, basename="seller-item-fulfilment")

urlpatterns = [
    path("delivery-quotes/", CustomerDeliveryQuoteCreateView.as_view(), name="customer-delivery-quote"),
    path("", include(router.urls)),
    path("track/<str:tracking_number>/", PublicTrackingViewSet.as_view({"get": "track"}), name="public_tracking"),
]
