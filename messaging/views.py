from django.db.models import Q
from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone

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

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        conversation = self.get_object()
        updated = conversation.messages.filter(
            read_at__isnull=True
        ).exclude(sender=request.user).update(read_at=timezone.now())
        return Response({"updated_count": updated})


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
