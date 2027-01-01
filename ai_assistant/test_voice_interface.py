from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Conversation, Message


class ETGVoiceWorkspaceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="voice-user",
            email="voice-user@example.test",
            password="Strong-test-password-123",
        )
        self.conversation = Conversation.objects.create(
            owner=self.user,
            division=Conversation.Division.GENERAL,
        )

    def test_voice_controls_are_available_only_in_authenticated_conversation_workspace(self):
        url = reverse("ai_assistant:conversation", args=[self.conversation.pk])
        anonymous = self.client.get(url)
        self.assertEqual(anonymous.status_code, 302)

        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-voice-listen')
        self.assertContains(response, 'data-voice-stop')
        self.assertContains(response, 'data-voice-language')
        self.assertContains(response, 'data-voice-choice')
        self.assertContains(response, 'ai_assistant/voice.js')
        self.assertContains(response, 'Voice input never sends a message automatically')

    def test_assistant_messages_have_explicit_read_aloud_controls(self):
        Message.objects.create(
            conversation=self.conversation,
            role=Message.Role.ASSISTANT,
            content="Welcome to ETG.",
        )
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("ai_assistant:conversation", args=[self.conversation.pk])
        )
        self.assertContains(response, "Welcome to ETG.")
        self.assertContains(response, "data-voice-speak")

    def test_voice_transcript_uses_existing_message_validation_and_consent_flow(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("ai_assistant:conversation", args=[self.conversation.pk]),
            {"action": "send", "content": "Please explain ETG services."},
        )
        self.assertEqual(response.status_code, 302)
        saved = Message.objects.get(conversation=self.conversation, role=Message.Role.USER)
        self.assertEqual(saved.content, "Please explain ETG services.")
        self.assertFalse(
            Message.objects.filter(
                conversation=self.conversation, role=Message.Role.ASSISTANT
            ).exists()
        )
