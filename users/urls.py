from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (UserViewSet, csrf, register, login_view, logout_view, me,\n                    request_verification_code, confirm_verification_code,\n                    refresh_customer_qr, verify_customer_qr, revoke_customer_qr)

router = DefaultRouter()
router.register("", UserViewSet, basename="user")

urlpatterns = [
    path("csrf/", csrf),
    path("register/", register),
    path("login/", login_view),
    path("logout/", logout_view),
    path("me/", me),\n    path("verification/request-otp/", request_verification_code),\n    path("verification/confirm-otp/", confirm_verification_code),\n    path("verification/qr/refresh/", refresh_customer_qr),\n    path("verification/qr/verify/", verify_customer_qr),\n    path("verification/qr/revoke/", revoke_customer_qr),
    path("", include(router.urls)),
]
