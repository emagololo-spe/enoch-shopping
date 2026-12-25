from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email", "role", "phone", "country", "currency", "email_verified", "phone_verified"]
        read_only_fields = ["id", "role", "email_verified", "phone_verified"]
