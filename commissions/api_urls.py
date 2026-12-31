from django.urls import path
from rest_framework.routers import DefaultRouter
from .api_views import ConfirmedRefundAdjustmentView, FinanceRefundReconciliationView

from .api_views import CommissionEntryViewSet

router = DefaultRouter()
router.register("", CommissionEntryViewSet, basename="commission-entries")
urlpatterns = [
    path("refund-adjustments/", ConfirmedRefundAdjustmentView.as_view(), name="confirmed-refund-adjustment"),
    path("refund-reconciliation/", FinanceRefundReconciliationView.as_view(), name="finance-refund-reconciliation"),
] + router.urls
