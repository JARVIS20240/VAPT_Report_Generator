"""Engagement hierarchy: Client → Project."""
from __future__ import annotations

from django.conf import settings
from django.db import models


class Client(models.Model):
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=32, unique=True, help_text="Short identifier, e.g. ACME")
    contact_email = models.EmailField(blank=True)
    logo = models.ImageField(upload_to="client_logos/", blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class Project(models.Model):
    """A discrete VAPT engagement under a client."""

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=200)
    scope = models.TextField(
        blank=True,
        help_text="Free-form scope description: domains, IP ranges, applications, exclusions.",
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    lead = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="led_projects",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="member_projects",
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-start_date", "name")

    def __str__(self) -> str:
        return f"{self.client.code} / {self.name}"

    def has_member(self, user) -> bool:
        """True if `user` is the lead, an explicit member, or an admin."""
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser or getattr(user, "role", None) == "admin":
            return True
        if self.lead_id == user.id:
            return True
        return self.members.filter(pk=user.pk).exists()
