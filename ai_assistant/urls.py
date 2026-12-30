from django.urls import path
from . import views

app_name = "ai_assistant"
urlpatterns = [
    path("", views.workspace, name="workspace"),
    path("conversations/<int:conversation_id>/", views.workspace, name="conversation"),
    path("conversations/<int:conversation_id>/archive/", views.archive_conversation, name="archive"),
    path("api/conversations/<int:conversation_id>/", views.conversation_api, name="conversation_api"),
    path("api/agent/capabilities/", views.agent_capabilities_api, name="agent_capabilities_api"),
    path("api/agent/invoke/", views.agent_invoke_api, name="agent_invoke_api"),
    path("business-os/provider/", views.provider_settings, name="provider_settings"),
    path("business-os/provider/status/", views.provider_status_api, name="provider_status_api"),
]
