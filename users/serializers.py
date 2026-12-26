from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    def update(self, instance, validated_data):
        from django.utils import timezone

        email_changed = "email" in validated_data and validated_data["email"].strip().lower() != instance.email.lower()
        phone_changed = "phone" in validated_data and validated_data["phone"] != instance.phone
        if email_changed:
            validated_data["email_verified"] = False
        if phone_changed:
            validated_data["phone_verified"] = False
        updated = super().update(instance, validated_data)
        if email_changed or phone_changed:
            from .models import CustomerVerificationCredential
            CustomerVerificationCredential.objects.filter(
                user=updated, revoked_at__isnull=True
            ).update(revoked_at=timezone.now())
        return updated

    class Meta:
        model = User
        fields = ["id", "username", "email", "role", "phone", "country", "currency", "email_verified", "phone_verified"]
        read_only_fields = ["id", "role", "email_verified", "phone_verified"]
