from django.urls import path
from . import views

app_name = "support"
urlpatterns = [
    path("communications/", views.customer_communication_centre, name="communication_centre"),
    path("business-os/customer-care/", views.staff_customer_care_dashboard, name="staff_customer_care"),
    path("business-os/supervisor-control/", views.staff_supervisor_control_centre, name="staff_supervisor_control_centre"),
    path("business-os/supervisor-control/tickets/<int:ticket_id>/reassign/", views.staff_supervisor_reassign_ticket, name="staff_supervisor_reassign_ticket"),
    path("business-os/supervisor-control/privacy/<int:request_id>/reassign/", views.staff_supervisor_reassign_privacy, name="staff_supervisor_reassign_privacy"),
    path("business-os/customer-care/tickets/<int:ticket_id>/assign/", views.staff_assign_ticket_to_me, name="staff_assign_ticket_to_me"),
    path("business-os/customer-care/tickets/<int:ticket_id>/escalate/", views.staff_escalate_ticket, name="staff_escalate_ticket"),
    path("business-os/customer-care/privacy/<int:request_id>/assign/", views.staff_assign_privacy_request_to_me, name="staff_assign_privacy_request_to_me"),
    path("business-os/customer-care/privacy/<int:request_id>/escalate/", views.staff_escalate_privacy_request, name="staff_escalate_privacy_request"),
    path("", views.ticket_list, name="ticket_list"),
    path("new/", views.ticket_create, name="ticket_create"),
    path("<int:ticket_id>/", views.ticket_detail, name="ticket_detail"),
    path("<int:ticket_id>/status/", views.ticket_update_status, name="ticket_update_status"),
]
