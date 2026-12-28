from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import PaymentViewSet, provider_webhook
from .cod_views import (
    CODCashDeclarationCreateView, CODDepositCreateView,
    CODReconciliationQueueView, CODReconciliationApproveView,
    CODReconciliationRejectView,
)

router = DefaultRouter()
router.register("", PaymentViewSet, basename="payment")
urlpatterns = router.urls + [
    path("webhooks/<str:provider>/", provider_webhook, name="provider-webhook"),
    path("cod/declarations/", CODCashDeclarationCreateView.as_view(), name="cod-cash-declaration"),
    path("admin/group-finance/cod-deposits/", CODDepositCreateView.as_view(), name="cod-central-deposit-create"),
    path("admin/group-finance/cod-reconciliations/", CODReconciliationQueueView.as_view(), name="cod-reconciliation-queue"),
    path("admin/group-finance/cod-reconciliations/<int:pk>/approve/", CODReconciliationApproveView.as_view(), name="cod-reconciliation-approve"),
    path("admin/group-finance/cod-reconciliations/<int:pk>/reject/", CODReconciliationRejectView.as_view(), name="cod-reconciliation-reject"),
]
