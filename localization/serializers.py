from rest_framework import serializers
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import Country, CurrencyRate, CountryMarketProfile, TaxRule


class CountrySerializer(serializers.ModelSerializer):
    class Meta:
        model = Country
        fields = "__all__"


class CurrencyRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = CurrencyRate
        fields = "__all__"


class CountryMarketProfileSerializer(serializers.ModelSerializer):
    country_name = serializers.CharField(source="country.name", read_only=True)

    class Meta:
        model = CountryMarketProfile
        fields = "__all__"
        read_only_fields = ("id", "reviewed_by", "reviewed_at", "created_at", "updated_at")

    def validate(self, attrs):
        instance = self.instance
        stage = attrs.get("stage", getattr(instance, "stage", CountryMarketProfile.Stage.PLANNED))
        if stage == CountryMarketProfile.Stage.LIVE:
            profile = instance or CountryMarketProfile()
            for key, value in attrs.items():
                setattr(profile, key, value)
            try:
                profile.clean()
            except DjangoValidationError as exc:
                raise serializers.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
        return attrs


class TaxRuleSerializer(serializers.ModelSerializer):
    country_name = serializers.CharField(source="country.name", read_only=True)

    class Meta:
        model = TaxRule
        fields = "__all__"
        read_only_fields = ("id", "status", "created_by", "approved_by", "approved_at", "created_at")

    def validate_rate(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Tax rate must be between 0 and 100 percent.")
        return value

    def validate(self, attrs):
        instance = self.instance
        start = attrs.get("effective_from", getattr(instance, "effective_from", None))
        end = attrs.get("effective_until", getattr(instance, "effective_until", None))
        if start and end and end < start:
            raise serializers.ValidationError({"effective_until": "End date cannot be earlier than start date."})
        return attrs
