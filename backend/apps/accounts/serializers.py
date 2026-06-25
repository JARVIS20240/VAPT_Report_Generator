"""DRF serializers for accounts."""
from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Role

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """Public-ish user shape returned from /api/me and /api/users."""

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "date_joined",
            "last_login",
        )
        read_only_fields = ("id", "date_joined", "last_login")


class UserCreateSerializer(serializers.ModelSerializer):
    """Used by admins via POST /api/users."""

    password = serializers.CharField(write_only=True, min_length=10, max_length=128)

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "role", "password", "is_active")
        read_only_fields = ("id",)

    def validate_role(self, value: str) -> str:
        if value not in Role.values:
            raise serializers.ValidationError(f"Invalid role; must be one of {Role.values}.")
        return value

    def create(self, validated_data: dict) -> "User":
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    """PATCH /api/users/{id} — admins change role / active state / names."""

    class Meta:
        model = User
        fields = ("first_name", "last_name", "role", "is_active")

    def validate_role(self, value: str) -> str:
        if value not in Role.values:
            raise serializers.ValidationError(f"Invalid role; must be one of {Role.values}.")
        return value


class LoginSerializer(TokenObtainPairSerializer):
    """Adds the user payload alongside `access` + `refresh` on login."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["email"] = user.email
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data
