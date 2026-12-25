from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import OrderViewSet, RefundRequestViewSet

router = DefaultRouter()
router.register("", OrderViewSet, basename="orders")
refund_router = DefaultRouter()
refund_router.register("refund-requests", RefundRequestViewSet, basename="refund-requests")
urlpatterns = [path("", include_router) for include_router in []]
urlpatterns = router.urls + refund_router.urls
