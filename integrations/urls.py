from django.urls import path
from . import views

app_name = "integrations"
urlpatterns = [
    path("broadcast/", views.broadcast_directory, name="broadcast_directory"),
    path("", views.directory, name="directory"),
    path("partners/", views.partner_network, name="partner_network"),
    path("business-os/partnership-enquiries/", views.partnership_enquiries, name="partnership_enquiries"),
    path("business-os/partnership-enquiries/<int:enquiry_id>/update/", views.update_partnership_enquiry, name="update_partnership_enquiry"),
    path("trade/", views.trade_opportunities, name="trade_opportunities"),
    path("trade/parties/", views.trade_party_directory, name="trade_party_directory"),
    path("trade/parties/apply/", views.trade_party_apply, name="trade_party_apply"),
    path("business-os/trade-parties/", views.trade_party_reviews, name="trade_party_reviews"),
    path("business-os/trade-parties/<int:profile_id>/update/", views.update_trade_party, name="update_trade_party"),
    path("business-os/trade-compliance/", views.trade_compliance_reviews, name="trade_compliance_reviews"),
    path("business-os/trade-evidence/", views.trade_evidence_register, name="trade_evidence_register"),
    path("business-os/trade-evidence/storage-check/", views.verify_trade_storage, name="verify_trade_storage"),
    path("business-os/trade-evidence/create/", views.create_trade_evidence_record, name="create_trade_evidence_record"),
    path("business-os/trade-evidence/upload/", views.upload_trade_evidence, name="upload_trade_evidence"),
    path("business-os/trade-evidence/<int:evidence_id>/update/", views.update_trade_evidence_record, name="update_trade_evidence_record"),
    path("business-os/trade-evidence/<int:evidence_id>/retrieve/", views.retrieve_trade_evidence, name="retrieve_trade_evidence"),
    path("business-os/trade-compliance/create/", views.create_trade_compliance_review, name="create_trade_compliance_review"),
    path("business-os/trade-compliance/<int:review_id>/update/", views.update_trade_compliance_review, name="update_trade_compliance_review"),
    path("business-os/trade-enquiries/", views.trade_enquiries, name="trade_enquiries"),
    path("business-os/trade-enquiries/<int:enquiry_id>/update/", views.update_trade_enquiry, name="update_trade_enquiry"),
    path("media/<int:asset_id>/retrieve/", views.retrieve_general_media, name="retrieve_general_media"),
    path("business-os/operational-incidents/", views.operational_incident_center, name="operational_incident_center"),
    path("business-os/operational-incidents/export/", views.export_operational_incidents, name="export_operational_incidents"),
    path("business-os/", views.management, name="management"),
    path("business-os/<int:connection_id>/update/", views.update_connection, name="update_connection"),
]
