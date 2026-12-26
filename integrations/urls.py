from django.urls import path
from . import views

app_name = "integrations"
urlpatterns = [
    path("", views.directory, name="directory"),
    path("partners/", views.partner_network, name="partner_network"),
    path("business-os/partnership-enquiries/", views.partnership_enquiries, name="partnership_enquiries"),
    path("business-os/partnership-enquiries/<int:enquiry_id>/update/", views.update_partnership_enquiry, name="update_partnership_enquiry"),
    path("trade/", views.trade_opportunities, name="trade_opportunities"),
    path("business-os/trade-enquiries/", views.trade_enquiries, name="trade_enquiries"),
    path("business-os/trade-enquiries/<int:enquiry_id>/update/", views.update_trade_enquiry, name="update_trade_enquiry"),
    path("business-os/", views.management, name="management"),
    path("business-os/<int:connection_id>/update/", views.update_connection, name="update_connection"),
]
