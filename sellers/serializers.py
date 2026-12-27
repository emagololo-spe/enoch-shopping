from rest_framework import serializers

from .models import SellerProfile


class SellerProfileSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.username", read_only=True)
    # Exact collection-point details must never appear in public seller listings.
    store_address = serializers.CharField(write_only=True, required=False, allow_blank=True)
    store_latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, write_only=True, required=False, allow_null=True
    )
    store_longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, write_only=True, required=False, allow_null=True
    )

    def validate(self, attrs):
        instance = self.instance
        latitude = attrs.get("store_latitude", getattr(instance, "store_latitude", None))
        longitude = attrs.get("store_longitude", getattr(instance, "store_longitude", None))
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError({
                "store_latitude": "Provide both store latitude and longitude, or leave both empty."
            })
        if latitude is not None:
            if not -90 <= float(latitude) <= 90:
                raise serializers.ValidationError({"store_latitude": "Latitude must be between -90 and 90."})
            if not -180 <= float(longitude) <= 180:
                raise serializers.ValidationError({"store_longitude": "Longitude must be between -180 and 180."})
        return attrs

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
            "store_address",
            "store_latitude",
            "store_longitude",
            "status",
            "commission_rate",
            "commission_agreement_reference",
            "commission_agreement_approved",
            "store_location_verified",
            "store_location_verified_at",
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
            "store_location_verified",
            "store_location_verified_at",
            "created_at",
            "updated_at",
        ]
