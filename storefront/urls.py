from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .pwa import service_worker
from users.etg_auth import ETGStaffLoginView


app_name = "storefront"

urlpatterns = [
    path("service-worker.js", service_worker, name="pwa_service_worker"),
    path("etg/login/", ETGStaffLoginView.as_view(), name="etg_login"),
    # ETG is the group-level landing page. The original shopping homepage
    # remains available as the Marketplace division.
    path("", views.etg_dashboard, name="etg_dashboard"),
    path("services/", views.etg_service_hub, name="etg_service_hub"),
    path("delivery-partner/", views.delivery_partner_portal, name="delivery_partner_portal"),
    path("business-os/product-governance/", views.etg_product_governance, name="etg_product_governance"),
    path("business-os/integration-registry/", views.etg_integration_registry, name="etg_integration_registry"),
    path("business-os/integration-requests/", views.etg_integration_requests, name="etg_integration_requests"),
    path("search/", views.global_search, name="global_search"),
    path("news/", views.news_feed, name="news_feed"),
    path("business-os/", views.business_os, name="business_os"),
    path("business-os/inventory-approvals/", views.staff_inventory_approval_center, name="staff_inventory_approval_center"),
    path("business-os/inventory-snapshot.csv", views.shopping_inventory_snapshot_csv, name="shopping_inventory_snapshot_csv"),
    path("messages/", views.messaging_workspace, name="messaging_workspace"),
    path("business-os/fulfilment/", views.staff_fulfilment_center, name="staff_fulfilment_center"),
    path("business-os/manual-delivery-assessments/", views.staff_manual_delivery_assessments, name="staff_manual_delivery_assessments"),
    path("business-os/returns-refunds/", views.staff_returns_refunds_center, name="staff_returns_refunds_center"),
    path("business-os/finance-reconciliation/", views.staff_finance_reconciliation_center, name="staff_finance_reconciliation_center"),
    path("business-os/financial-control/", views.staff_financial_control_center, name="staff_financial_control_center"),
    path("business-os/finance-operations/", views.staff_finance_operations_center, name="staff_finance_operations_center"),
    path("business-os/storage/", views.staff_storage_management_center, name="staff_storage_management_center"),
    path("business-os/infrastructure/", views.staff_infrastructure_operations_center, name="staff_infrastructure_operations_center"),
    path("business-os/ledger-reconciliation/", views.staff_ledger_reconciliation_center, name="staff_ledger_reconciliation_center"),
    path("marketplace/", views.home, name="home"),
    # Backwards-compatible route name referenced by the marketplace template.
    path("marketplace/", views.home, name="marketplace"),
    path("marketplace/product/<slug:slug>/", views.product_detail, name="product_detail"),
    path("sellers/", views.seller_directory, name="sellers"),
    path("sellers/<slug:store_slug>/", views.seller_storefront, name="seller_storefront"),
    path("cart/", views.page, {"template": "storefront/cart.html"}, name="cart"),
    path("wishlist/", views.page, {"template": "storefront/wishlist.html"}, name="wishlist"),
    path("account/", views.page, {"template": "storefront/account.html"}, name="account"),
    path("account/delivery-assessments/", views.customer_delivery_assessments, name="customer_delivery_assessments"),
    path("etg/account/", views.etg_account_profile, name="etg_account_profile"),
    path("login/", views.page, {"template": "storefront/login.html"}, name="login"),
    path("register/", views.page, {"template": "storefront/register.html"}, name="register"),
    path("orders/", views.page, {"template": "storefront/orders.html"}, name="orders"),
    path("orders/<int:order_id>/", views.page, {"template": "storefront/order_detail.html"}, name="order_detail"),
    path("checkout/", views.page, {"template": "storefront/checkout.html"}, name="checkout"),
    path("payment/", views.page, {"template": "storefront/payment.html"}, name="payment"),
    path("tracking/", views.page, {"template": "storefront/tracking.html"}, name="tracking"),
    path("seller-center/status/", views.seller_account_status, name="seller_account_status"),
    path("seller-center/evidence/<int:evidence_id>/download/", views.seller_case_evidence_download, name="seller_case_evidence_download"),
    path("seller-center/", views.seller_dashboard, name="seller_dashboard"),
    path("seller-center/inventory-snapshot.csv", views.seller_inventory_snapshot_csv, name="seller_inventory_snapshot_csv"),
    path("seller-center/products/", views.seller_product_management, name="seller_products"),
    path("seller-center/products/add/", views.seller_product_create, name="seller_product_create"),
    path("seller-center/products/<int:product_id>/edit/", views.seller_product_edit, name="seller_product_edit"),
    path("business-os/product-moderation/", views.staff_product_moderation, name="staff_product_moderation"),
    path("business-os/seller-reviews/", views.staff_seller_review_center, name="staff_seller_review_center"),
    path("business-os/seller-reviews/<int:seller_id>/", views.staff_seller_case_detail, name="staff_seller_case_detail"),
    path("business-os/seller-reviews/<int:seller_id>/decision/", views.staff_seller_case_decision, name="staff_seller_case_decision"),
    path("business-os/seller-reviews/<int:seller_id>/assign/", views.staff_assign_seller_case_review, name="staff_assign_seller_case_review"),
    path("business-os/my-seller-investigations/", views.staff_assigned_seller_cases, name="staff_assigned_seller_cases"),
    path("business-os/my-seller-investigations/<int:seller_id>/", views.staff_assigned_seller_case_detail, name="staff_assigned_seller_case_detail"),
    path("seller-center/orders/", views.seller_order_management, name="seller_orders"),
    path("seller-center/fulfilments/", views.page, {"template": "storefront/seller_fulfilments.html"}, name="seller_fulfilments"),
    path("notifications/", views.page, {"template": "storefront/notifications.html"}, name="notifications"),
    path("returns/", views.page, {"template": "storefront/returns.html"}, name="returns"),
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="storefront/password_reset.html",
            email_template_name="storefront/password_reset_email.html",
            subject_template_name="storefront/password_reset_subject.txt",
            success_url="/password-reset/done/",
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="storefront/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="storefront/password_reset_confirm.html",
            success_url="/password-reset/complete/",
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="storefront/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
]
