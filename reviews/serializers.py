from rest_framework import serializers

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id", "product", "user_name", "rating", "title", "comment",
            "verified_purchase", "created_at",
        ]
        read_only_fields = ["id", "user_name", "verified_purchase", "created_at"]

    def validate_product(self, value):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            existing = Review.objects.filter(product=value, user=request.user)
            if self.instance:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError("You have already reviewed this product.")
        return value

    def validate_rating(self, value):
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 5:
            raise serializers.ValidationError("Rating must be a whole number from 1 to 5.")
        return value

    def validate_title(self, value):
        if len(value.strip()) > 160:
            raise serializers.ValidationError("Review title must be 160 characters or fewer.")
        return value.strip()

    def validate_comment(self, value):
        if len(value) > 3000:
            raise serializers.ValidationError("Review comment must be 3,000 characters or fewer.")
        return value.strip()
