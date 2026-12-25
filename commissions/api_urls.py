from rest_framework.routers import DefaultRouter

from .api_views import CommissionEntryViewSet

router = DefaultRouter()
router.register("", CommissionEntryViewSet, basename="commission-entries")
urlpatterns = router.urls
