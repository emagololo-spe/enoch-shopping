from rest_framework.routers import DefaultRouter
from .views import OrderViewSet, RefundRequestViewSet

router = DefaultRouter()
router.register("", OrderViewSet, basename="orders")
refund_router = DefaultRouter()
refund_router.register("refund-requests", RefundRequestViewSet, basename="refund-requests")
urlpatterns = router.urls + refund_router.urls
