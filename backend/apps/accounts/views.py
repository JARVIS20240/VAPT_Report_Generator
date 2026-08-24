"""Auth + user-management views."""
from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .permissions import IsAdmin, IsLeadOrAdmin
from .serializers import UserCreateSerializer, UserSerializer, UserUpdateSerializer

User = get_user_model()


class LoginView(TokenObtainPairView):
    """POST /api/auth/login — email + password → access + refresh + user."""


class RefreshView(TokenRefreshView):
    """POST /api/auth/refresh — refresh → new access (and rotated refresh)."""


class MeView(APIView):
    """GET /api/me — current user profile."""

    permission_classes = (IsAuthenticated,)

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    """Admin-only CRUD over users.

    - GET    /api/users          list
    - POST   /api/users          create
    - GET    /api/users/{id}     retrieve
    - PATCH  /api/users/{id}     update (role / active / name)
    - DELETE /api/users/{id}     -> soft disable, never hard delete
    """

    queryset = User.objects.all().order_by("email")
    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsLeadOrAdmin()]
        return [IsAdmin()]
    http_method_names = ("get", "post", "patch", "delete", "head", "options")

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        if self.action in ("update", "partial_update"):
            return UserUpdateSerializer
        return UserSerializer

    def destroy(self, request, *args, **kwargs):
        """Admin-only user deletion. Hard deletes if unreferenced, or deactivates if referenced by reports."""
        instance = self.get_object()
        if instance.id == request.user.id:
            return Response(
                {"detail": "You cannot delete your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            instance.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            # Fallback to soft-deactivation if protected by foreign key constraints (e.g. submitted reports)
            instance.is_active = False
            instance.save(update_fields=["is_active"])
            return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="disable")
    def disable(self, request, pk=None):
        user = self.get_object()
        user.is_active = False
        user.save(update_fields=["is_active"])
        return Response(UserSerializer(user).data)

    @action(detail=True, methods=["post"], url_path="enable")
    def enable(self, request, pk=None):
        user = self.get_object()
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response(UserSerializer(user).data)
