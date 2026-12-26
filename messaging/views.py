from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from catalog.models import Product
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
            .order_by("-created_at", "-pk")
            .annotate(
                unread_count=Count(
                    "messages",
                    filter=Q(messages__read_at__isnull=True)
                    & ~Q(messages__sender=user),
                )
            )
            .distinct()
        )

    def perform_create(self, serializer):
        serializer.save(buyer=self.request.user)

    @action(detail=False, methods=["post"], url_path="start")
    def start(self, request):
        """Start or reuse a buyer conversation for an active seller product."""
        product_id = request.data.get("product")
        if not product_id:
            raise ValidationError({"product": "A product ID is required."})

        with transaction.atomic():
            product = get_object_or_404(
                Product.objects.select_for_update().select_related("seller"),
                pk=product_id,
                status=Product.Status.ACTIVE,
            )
            if product.seller_id is None:
                raise ValidationError(
                    {"product": "This platform-owned listing has no external seller inbox."}
                )
            if product.seller.user_id == request.user.pk:
                raise ValidationError(
                    {"product": "You cannot start a buyer conversation with your own store."}
                )

            conversation, created = Conversation.objects.get_or_create(
                buyer=request.user,
                seller=product.seller,
                product=product,
            )
            conversation = self.get_queryset().get(pk=conversation.pk)
            serializer = self.get_serializer(conversation)
            return Response(
                serializer.data,
                status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
            )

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
        queryset = (
            Message.objects.filter(
                Q(conversation__buyer=user) | Q(conversation__seller__user=user)
            )
            .select_related("conversation", "sender")
            .order_by("created_at", "pk")
            .distinct()
        )
        conversation_id = self.request.query_params.get("conversation")
        if conversation_id:
            queryset = queryset.filter(conversation_id=conversation_id)
        return queryset

    def perform_create(self, serializer):
        serializer.save(sender=self.request.user)
