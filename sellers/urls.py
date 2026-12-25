from rest_framework.routers import DefaultRouter
from .views import SellerProfileViewSet
from .payout_views import SellerPayoutListCreateView
from django.urls import path

router = DefaultRouter()
router.register("", SellerProfileViewSet, basename="sellers")
urlpatterns = [path("payouts/", SellerPayoutListCreateView.as_view(), name="seller-payouts")] + router.urls
