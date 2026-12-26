from rest_framework.routers import SimpleRouter
from .views import OrderViewSet, RefundRequestViewSet

router = SimpleRouter()
router.register("refund-requests", RefundRequestViewSet, basename="refund-requests")
router.register("", OrderViewSet, basename="orders")
urlpatterns = router.urls
