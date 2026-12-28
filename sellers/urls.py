from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import SellerProfileViewSet
from .payout_views import SellerPayoutListCreateView
from .payout_destination_views import SellerPayoutDestinationView
from .wallet_views import SellerWalletStatementView

router = DefaultRouter()
router.register("", SellerProfileViewSet, basename="sellers")
urlpatterns = [
    path("wallet/", SellerWalletStatementView.as_view(), name="seller-wallet"),
    path("payouts/", SellerPayoutListCreateView.as_view(), name="seller-payouts"),
    path("payout-destination/", SellerPayoutDestinationView.as_view(), name="seller-payout-destination"),
] + router.urls
