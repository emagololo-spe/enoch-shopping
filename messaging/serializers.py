from rest_framework import serializers

from .models import Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    sender_username = serializers.CharField(source="sender.username", read_only=True)

    class Meta:
        model = Message
        fields = "__all__"
        read_only_fields = ["sender", "created_at", "read_at"]

    def validate_conversation(self, conversation):
        user = self.context["request"].user
        if conversation.buyer_id != user.pk and conversation.seller.user_id != user.pk:
            raise serializers.ValidationError(
                "You are not a participant in this conversation."
            )
        return conversation


class ConversationSerializer(serializers.ModelSerializer):
    messages = MessageSerializer(many=True, read_only=True)
    seller_name = serializers.CharField(source="seller.store_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = Conversation
        fields = "__all__"
        read_only_fields = ["buyer", "created_at"]

    def validate(self, attrs):
        seller = attrs.get("seller", getattr(self.instance, "seller", None))
        product = attrs.get("product", getattr(self.instance, "product", None))
        if product and seller and product.seller_id != seller.pk:
            raise serializers.ValidationError(
                {"product": "The selected product does not belong to this seller."}
            )
        return attrs
