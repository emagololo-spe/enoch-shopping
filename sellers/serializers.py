from rest_framework import serializers

from .models import SellerProfile


class SellerProfileSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = SellerProfile
        fields = [
            "id",
            "user",
            "user_name",
            "store_name",
            "store_slug",
            "description",
            "country_code",
            "default_currency",
            "status",
            "commission_rate",
            "commission_agreement_reference",
            "commission_agreement_approved",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "user_name",
            "status",
            "commission_rate",
            "commission_agreement_reference",
            "commission_agreement_approved",
            "created_at",
            "updated_at",
        ]
