from rest_framework.routers import SimpleRouter
from .views import OrderViewSet, RefundRequestViewSet

router = SimpleRouter()
router.register("", OrderViewSet, basename="orders")
router.register("refund-requests", RefundRequestViewSet, basename="refund-requests")
urlpatterns = router.urls
