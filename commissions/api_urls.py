from django.urls import path
from rest_framework.routers import DefaultRouter
from .api_views import ConfirmedRefundAdjustmentView

from .api_views import CommissionEntryViewSet

router = DefaultRouter()
router.register("", CommissionEntryViewSet, basename="commission-entries")
urlpatterns = [path("refund-adjustments/", ConfirmedRefundAdjustmentView.as_view(), name="confirmed-refund-adjustment")] + router.urls
