from rest_framework import serializers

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
        # Revenue attribution is not implemented. Never imply an estimate
        # is a verified financial return.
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
        if self.instance and self.instance.status != "draft":
            raise serializers.ValidationError("Only draft campaigns can be edited.")
        return attrs


class CampaignOwnedSerializer(serializers.ModelSerializer):
    """Base serializer that only accepts campaigns owned by the signed-in user."""

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            fields["campaign"].queryset = AdCampaign.objects.filter(
                advertiser=request.user,
                status="draft",
            )
        else:
            fields["campaign"].queryset = AdCampaign.objects.none()
        return fields


class VideoAdSerializer(CampaignOwnedSerializer):
    view_through_rate = serializers.FloatField(read_only=True)

    class Meta:
        model = VideoAd
        fields = "__all__"
        read_only_fields = (
            "id", "views", "clicks", "active", "created_at",
            "updated_at", "view_through_rate",
        )


class BannerSerializer(CampaignOwnedSerializer):
    ctr = serializers.FloatField(read_only=True)

    class Meta:
        model = Banner
        fields = "__all__"
        read_only_fields = (
            "id", "impressions", "clicks", "active", "created_at",
            "updated_at", "ctr",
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
        # Only allow the advertiser to promote a product in their own
        # verified seller catalogue. Platform-owned products require staff
        # sponsorship and are not advertiser-self-service.
        seller = getattr(product, "seller", None)
        if not seller or seller.user_id != request.user.id or seller.status != "verified":
            raise serializers.ValidationError("You may only promote products in your own verified store.")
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

    class Meta:
        model = Sponsorship
        fields = "__all__"
        read_only_fields = (
            "id", "sponsor", "impressions", "clicks", "active",
            "created_at", "updated_at", "ctr",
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
