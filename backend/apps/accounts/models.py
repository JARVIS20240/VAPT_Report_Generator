"""Accounts: custom User with a role enum."""
from __future__ import annotations

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    LEAD = "lead", "Team Lead"
    ANALYST = "analyst", "Analyst"
    VIEWER = "viewer", "Viewer"


class EmailUserManager(UserManager):
    """Lets create_user / create_superuser be called with `email=` as the
    login handle. `username` is auto-derived from email."""

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("email is required")
        email = self.normalize_email(email)
        username = extra.pop("username", None) or email
        user = self.model(email=email, username=username, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email=None, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email=None, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", Role.ADMIN)
        if extra.get("is_staff") is not True:
            raise ValueError("superuser must have is_staff=True")
        if extra.get("is_superuser") is not True:
            raise ValueError("superuser must have is_superuser=True")
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    """
    Email is the login handle. `username` is kept (Django requires it on
    AbstractUser) but mirrored from email at save time.
    """

    email = models.EmailField(unique=True)
    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.VIEWER,
    )
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = EmailUserManager()

    def save(self, *args, **kwargs):
        if not self.username:
            self.username = self.email
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"

    # ------------------------------------------------------------------
    # Convenience role checks used by permissions.py and frontend mirror.
    # ------------------------------------------------------------------
    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_lead(self) -> bool:
        return self.role == Role.LEAD

    @property
    def is_analyst(self) -> bool:
        return self.role == Role.ANALYST

    @property
    def is_viewer(self) -> bool:
        return self.role == Role.VIEWER
