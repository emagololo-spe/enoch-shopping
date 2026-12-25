from rest_framework.routers import DefaultRouter

from django.urls import path

from .views import (
    AdCampaignViewSet,
    VideoAdViewSet,
    BannerViewSet,
    ProductPromotionViewSet,
    SponsorshipViewSet,
    AdRequestViewSet,
    AdAnalyticsView,
    staff_campaign_moderation,
)

router = DefaultRouter()
router.register("campaigns", AdCampaignViewSet, basename="advertising-campaign")
router.register("video-ads", VideoAdViewSet, basename="advertising-video-ad")
router.register("banners", BannerViewSet, basename="advertising-banner")
router.register("product-promotions", ProductPromotionViewSet, basename="advertising-product-promotion")
router.register("sponsorships", SponsorshipViewSet, basename="advertising-sponsorship")
router.register("requests", AdRequestViewSet, basename="advertising-request")
router.register("analytics", AdAnalyticsView, basename="advertising-analytics")

urlpatterns = [
    path("staff/moderation/", staff_campaign_moderation, name="advertising_staff_moderation"),
    *router.urls,
]
