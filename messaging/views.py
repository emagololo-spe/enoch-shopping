from django.db.models import Q
from rest_framework import mixins, permissions, viewsets

from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer


class ConversationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ConversationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return (
            Conversation.objects.filter(
                Q(buyer=user) | Q(seller__user=user)
            )
            .select_related("buyer", "seller", "product")
            .prefetch_related("messages")
            .distinct()
        )

    def perform_create(self, serializer):
        serializer.save(buyer=self.request.user)


class MessageViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return (
            Message.objects.filter(
                Q(conversation__buyer=user) | Q(conversation__seller__user=user)
            )
            .select_related("conversation", "sender")
            .distinct()
        )

    def perform_create(self, serializer):
        serializer.save(sender=self.request.user)
