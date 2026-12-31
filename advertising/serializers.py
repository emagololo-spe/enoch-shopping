from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from django.urls import reverse

from .upload_security import reject_direct_media_upload

from .models import (
    AdCampaign,
    VideoAd,
    Banner,
    ProductPromotion,
    AdMetrics,
    Sponsorship,
    AdRequest,
)


class AdCampaignSerializer(serializers.ModelSerializer):
    ctr = serializers.FloatField(read_only=True)
    conversion_rate = serializers.FloatField(read_only=True)
    roi = serializers.SerializerMethodField()

    class Meta:
        model = AdCampaign
        fields = "__all__"
        read_only_fields = (
            "id", "advertiser", "status", "spent", "impressions",
            "clicks", "conversions", "created_at", "updated_at",
            "ctr", "conversion_rate", "roi",
        )

    def get_roi(self, obj):
        return None

    def validate_budget(self, value):
        if value <= 0:
            raise serializers.ValidationError("Campaign budget must be greater than zero.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"end_date": "End date must be after start date."})
        if self.instance and self.instance.status not in {"draft", "rejected"}:
            raise serializers.ValidationError("Only draft or rejected campaigns can be edited.")
        return attrs


class CampaignOwnedSerializer(serializers.ModelSerializer):
    """Only accepts and edits creatives for campaigns still in draft/rejected."""

    def validate(self, attrs):
        if self.instance and self.instance.campaign.status not in {"draft", "rejected"}:
            raise serializers.ValidationError(
                "Creatives cannot be edited after campaign submission."
            )
        return super().validate(attrs)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            fields["campaign"].queryset = AdCampaign.objects.filter(
                advertiser=request.user,
                status__in=("draft", "rejected"),
            )
        else:
            fields["campaign"].queryset = AdCampaign.objects.none()
        return fields


class VideoAdSerializer(CampaignOwnedSerializer):
    view_through_rate = serializers.FloatField(read_only=True)

    def validate_video_file(self, value):
        try:
            return reject_direct_media_upload(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from None

    def validate_thumbnail(self, value):
        try:
            return reject_direct_media_upload(value)
        except Exception:
            raise serializers.ValidationError("Use the secure ETG media upload workflow.") from None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.video_media_asset_id:
            data["video_file"] = reverse("public_advertising_media", kwargs={
                "creative_type": "videoad", "creative_id": instance.pk, "slot": "video_file",
            })
        if instance.thumbnail_media_asset_id:
            data["thumbnail"] = reverse("public_advertising_media", kwargs={
                "creative_type": "videoad", "creative_id": instance.pk, "slot": "thumbnail",
            })
        return data

    class Meta:
        model = VideoAd
        fields = "__all__"
        read_only_fields = (
            "id", "views", "clicks", "active", "created_at",
            "updated_at", "view_through_rate", "video_media_asset",
            "thumbnail_media_asset",
        )


class BannerSerializer(CampaignOwnedSerializer):
    ctr = serializers.FloatField(read_only=True)

    def validate_image(self, value):
        try:
            return reject_direct_media_upload(value)
        except Exception:
            raise serializers.ValidationError("Use the secure ETG media upload workflow.") from None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.media_asset_id:
            data["image"] = reverse("public_advertising_media", kwargs={
                "creative_type": "banner", "creative_id": instance.pk, "slot": "image",
            })
        return data

    class Meta:
        model = Banner
        fields = "__all__"
        read_only_fields = (
            "id", "impressions", "clicks", "active", "created_at",
            "updated_at", "ctr", "media_asset",
        )


class ProductPromotionSerializer(CampaignOwnedSerializer):
    conversion_rate = serializers.FloatField(read_only=True)

    class Meta:
        model = ProductPromotion
        fields = "__all__"
        read_only_fields = (
            "id", "impressions", "conversions", "active", "created_at",
            "updated_at", "conversion_rate",
        )

    def validate_product(self, product):
        request = self.context.get("request")
        seller = getattr(product, "seller", None)
        if (
            not request
            or not request.user.is_authenticated
            or not seller
            or seller.user_id != request.user.id
            or seller.status != "verified"
            or product.status != "active"
        ):
            raise serializers.ValidationError(
                "You may only promote active products in your own verified store."
            )
        return product


class AdMetricsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdMetrics
        fields = "__all__"

    def get_fields(self):
        fields = super().get_fields()
        for field in fields.values():
            field.read_only = True
        return fields


class SponsorshipSerializer(serializers.ModelSerializer):
    ctr = serializers.FloatField(read_only=True)

    def validate_logo(self, value):
        try:
            return reject_direct_media_upload(value)
        except Exception:
            raise serializers.ValidationError("Use the secure ETG media upload workflow.") from None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.logo_media_asset_id:
            data["logo"] = reverse("public_advertising_media", kwargs={
                "creative_type": "sponsorship", "creative_id": instance.pk, "slot": "logo",
            })
        return data

    class Meta:
        model = Sponsorship
        fields = "__all__"
        read_only_fields = (
            "id", "sponsor", "impressions", "clicks", "active",
            "created_at", "updated_at", "ctr", "logo_media_asset",
        )

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        amount = attrs.get("amount", getattr(self.instance, "amount", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"end_date": "End date must be after start date."})
        if amount is not None and amount <= 0:
            raise serializers.ValidationError({"amount": "Sponsorship amount must be greater than zero."})
        if self.instance and self.instance.active:
            raise serializers.ValidationError("Active sponsorships cannot be edited.")
        return attrs


class AdRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdRequest
        fields = "__all__"
        read_only_fields = (
            "id", "advertiser", "status", "rejection_reason",
            "created_at", "updated_at",
        )

    def validate_budget(self, value):
        if value <= 0:
            raise serializers.ValidationError("Requested budget must be greater than zero.")
        return value

    def validate_duration_days(self, value):
        if value < 1 or value > 365:
            raise serializers.ValidationError("Campaign duration must be between 1 and 365 days.")
        return value
