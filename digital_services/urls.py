from django.urls import path

from . import views

app_name = "digital_services"

urlpatterns = [
    path("", views.service_catalog, name="catalog"),
    path("my-requests/", views.my_service_requests, name="my_requests"),
    path("<slug:slug>/", views.service_detail, name="detail"),
    path("<slug:slug>/request/", views.submit_service_request, name="request"),
]
