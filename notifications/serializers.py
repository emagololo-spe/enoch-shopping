from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    target_url = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = "__all__"
        read_only_fields = ["user", "created_at", "target_url"]

    def get_target_url(self, obj):
        """Return only an order URL the signed-in recipient is allowed to view."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or obj.user_id != user.pk:
            return None

        if obj.related_type == "order" and obj.related_id:
            from orders.models import Order
            if Order.objects.filter(pk=obj.related_id, user=user).exists():
                return f"/orders/{obj.related_id}/"

        if obj.related_type == "shipment" and obj.related_id:
            from shipping.models import Shipment
            order_id = Shipment.objects.filter(
                pk=obj.related_id, order__user=user
            ).values_list("order_id", flat=True).first()
            if order_id:
                return f"/orders/{order_id}/"

        return None
