from rest_framework import serializers

from sellers.models import SellerProfile

from .models import Category, Product


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = "__all__"


class ProductSerializer(serializers.ModelSerializer):
    seller_name = serializers.CharField(
        source="seller.store_name",
        read_only=True,
        allow_null=True,
    )
    seller_verified = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="category.name", read_only=True)
    primary_image_url = serializers.SerializerMethodField()
    average_rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = "__all__"
        read_only_fields = [
            "id",
            "seller",
            "status",
            "commission_rate",
            "is_featured",
            "created_at",
            "updated_at",
        ]

    def get_primary_image_url(self, obj):
        image = next((item for item in obj.images.all() if item.is_primary), None)
        if not image:
            return None
        return f"/api/catalog/products/{obj.pk}/images/{image.pk}/"

    def get_average_rating(self, obj):
        # Values are annotated by ProductViewSet to avoid per-product queries.
        return getattr(obj, "average_rating", None)

    def get_review_count(self, obj):
        return getattr(obj, "review_count", 0)

    def get_seller_verified(self, obj):
        return bool(
            obj.seller_id
            and obj.seller.status == SellerProfile.Status.VERIFIED
        )
