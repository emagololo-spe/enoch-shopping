from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static
from config.health import etg_health_centre, health
from admin_api import dashboard, finance_dashboard
from users.security_operations import security_operations_centre
from users.blacksite import black_site_dashboard
from ai_assistant.control_centre import ai_control_centre
from users.views import (customer_security_center, customer_privacy_centre, withdraw_customer_privacy_request, customer_privacy_request_queue, etg_access_control_centre, etg_invitation_accept, etg_staff_profile_update, etg_staff_offboard, etg_staff_task_centre, etg_staff_people_centre, etg_staff_performance_reports, etg_strategic_objectives)
from shipping.views import shipment_verification_console, driver_operations_portal
from advertising.views import (staff_campaign_moderation, staff_campaign_billing, advertiser_campaign_center, advertiser_campaign_invoice, public_advertising_media, advertising_media_access_audit)
from integrations.views import (general_media_moderation_center, general_media_moderation_api, general_media_moderation_action_api)

urlpatterns = [
    path("account/security/", customer_security_center, name="customer_security_center"),
    path("business-os/cybersecurity/", security_operations_centre, name="etg_security_operations_centre"),
    path("business-os/black-site/", black_site_dashboard, name="etg_black_site_dashboard"),
    path("business-os/ai/", ai_control_centre, name="etg_ai_control_centre"),
    path("business-os/access-control/", etg_access_control_centre, name="etg_access_control_centre"),
    path("business-os/staff/<int:user_id>/profile/", etg_staff_profile_update, name="etg_staff_profile_update"),
    path("business-os/staff/<int:user_id>/offboard/", etg_staff_offboard, name="etg_staff_offboard"),
    path("business-os/tasks/", etg_staff_task_centre, name="etg_staff_task_centre"),
    path("business-os/people/", etg_staff_people_centre, name="etg_staff_people_centre"),
    path("business-os/performance/", etg_staff_performance_reports, name="etg_staff_performance_reports"),
    path("business-os/objectives/", etg_strategic_objectives, name="etg_strategic_objectives"),
    path("etg/invitations/accept/", etg_invitation_accept, name="etg_invitation_accept"),
    path("account/privacy/", customer_privacy_centre, name="customer_privacy_centre"),
    path("business-os/privacy-requests/", customer_privacy_request_queue, name="customer_privacy_request_queue"),
    path("account/privacy/requests/<int:request_id>/withdraw/", withdraw_customer_privacy_request, name="withdraw_customer_privacy_request"),
    path("business-os/shipment-verification/", shipment_verification_console, name="shipment_verification_console"),
    path("driver/operations/", driver_operations_portal, name="driver_operations_portal"),
    path("advertising/campaigns/", advertiser_campaign_center, name="advertiser_campaign_center"),
    path("advertising/invoices/<int:invoice_id>/", advertiser_campaign_invoice, name="advertiser_campaign_invoice"),
    path("advertising/media/<str:creative_type>/<int:creative_id>/<str:slot>/", public_advertising_media, name="public_advertising_media"),
    path("business-os/advertising/media-audit/", advertising_media_access_audit, name="advertising_media_access_audit"),
    path("business-os/advertising/moderation/", staff_campaign_moderation, name="advertising_staff_moderation"),
    path("business-os/media-moderation/", general_media_moderation_center, name="general_media_moderation_center"),
    path("business-os/advertising/billing/", staff_campaign_billing, name="advertising_staff_billing"),
    path("learn/", include("education.urls")),
    path("support/", include("support.urls")),
    path("integrations/", include("integrations.urls")),
    path("ai/", include("ai_assistant.urls")),
    path("digital-services/", include("digital_services.urls")),
    path("", include("storefront.urls")),
    path("admin/", admin.site.urls),
    path("health/", health),
    path("business-os/health/", etg_health_centre, name="etg_health_centre"),
    path("api/admin/dashboard/", dashboard),
    path("api/admin/finance/", finance_dashboard),
    path("api/admin/general-media/", general_media_moderation_api, name="general_media_moderation_api"),
    path("api/admin/general-media/<int:asset_id>/action/", general_media_moderation_action_api, name="general_media_moderation_action_api"),
    path("api/admin/group-finance/", include("group_finance.urls")),
    path("api/users/", include("users.urls")),
    path("api/sellers/", include("sellers.urls")),
    path("api/catalog/", include("catalog.urls")),
    path("api/cart/", include("cart.urls")),
    path("api/orders/", include("orders.urls")),
    path("api/reviews/", include("reviews.urls")),
    path("api/messages/", include("messaging.urls")),
    path("api/localization/", include("localization.urls")),
    path("api/payments/", include("payments.urls")),
    path("api/commissions/", include("commissions.api_urls")),
    path("api/shipping/", include("shipping.urls")),
    path("api/notifications/", include("notifications.urls")),
    path("api/advertising/", include("advertising.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
