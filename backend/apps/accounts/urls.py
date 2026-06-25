from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=False)
router.register(r"users", views.UserViewSet, basename="user")

urlpatterns = [
    path("auth/login", views.LoginView.as_view(), name="auth_login"),
    path("auth/refresh", views.RefreshView.as_view(), name="auth_refresh"),
    path("me", views.MeView.as_view(), name="me"),
    path("", include(router.urls)),
]
