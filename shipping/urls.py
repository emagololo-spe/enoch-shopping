from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .courier_dispatch import CourierJobAcceptView, CourierJobBoardView, CourierJobPublishView
from .courier_payout_views import CourierPayoutDestinationView
from .courier_earnings_views import CourierEarningsSelfView
from .views import DeliveryPartnerApplicationView, DeliveryPartnerApplicationReviewView, CustomerDeliveryQuoteCreateView, ManualDeliveryAssessmentCreateView, ManualDeliveryAssessmentReviewView, ManualDeliveryAssessmentAcceptView, ManualDeliveryAssessmentCancelView, CustomerDeliveryLocationViewSet, ShippingZoneViewSet, ShipmentViewSet, ReturnRequestViewSet, PublicTrackingViewSet, SellerItemFulfilmentViewSet

router = DefaultRouter()
router.register(r"delivery-locations", CustomerDeliveryLocationViewSet, basename="customer-delivery-location")
router.register(r"zones", ShippingZoneViewSet, basename="shipping-zone")
router.register(r"shipments", ShipmentViewSet, basename="shipment")
router.register(r"returns", ReturnRequestViewSet, basename="return-request")
router.register(r"public", PublicTrackingViewSet, basename="public-tracking")
router.register(r"seller-fulfilments", SellerItemFulfilmentViewSet, basename="seller-item-fulfilment")

urlpatterns = [
    path("courier/payout-destination/", CourierPayoutDestinationView.as_view(), name="courier-payout-destination"),
    path("courier/earnings/", CourierEarningsSelfView.as_view(), name="courier-earnings"),
    path("courier/jobs/", CourierJobBoardView.as_view(), name="courier-job-board"),
    path("courier/jobs/publish/", CourierJobPublishView.as_view(), name="courier-job-publish"),
    path("courier/jobs/<int:job_id>/accept/", CourierJobAcceptView.as_view(), name="courier-job-accept"),
    path("delivery-partners/applications/", DeliveryPartnerApplicationView.as_view(), name="delivery-partner-application"),
    path("delivery-partners/applications/<int:application_id>/review/", DeliveryPartnerApplicationReviewView.as_view(), name="delivery-partner-application-review"),
    path("delivery-quotes/", CustomerDeliveryQuoteCreateView.as_view(), name="customer-delivery-quote"),
    path("manual-delivery-assessments/", ManualDeliveryAssessmentCreateView.as_view(), name="manual-delivery-assessment-create"),
    path("manual-delivery-assessments/review-queue/", ManualDeliveryAssessmentReviewView.as_view(), name="manual-delivery-assessment-review-queue"),
    path("manual-delivery-assessments/<int:assessment_id>/review/", ManualDeliveryAssessmentReviewView.as_view(), name="manual-delivery-assessment-review"),
    path("manual-delivery-assessments/<int:assessment_id>/accept/", ManualDeliveryAssessmentAcceptView.as_view(), name="manual-delivery-assessment-accept"),
    path("manual-delivery-assessments/<int:assessment_id>/cancel/", ManualDeliveryAssessmentCancelView.as_view(), name="manual-delivery-assessment-cancel"),
    path("", include(router.urls)),
    path("track/<str:tracking_number>/", PublicTrackingViewSet.as_view({"get": "track"}), name="public_tracking"),
]
