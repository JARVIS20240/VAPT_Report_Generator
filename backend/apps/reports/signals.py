"""Signals for the reports app."""
from __future__ import annotations

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Report, SharedReportContext


@receiver(post_save, sender=Report)
def create_shared_report_context(sender, instance, created, **kwargs):
    if created:
        SharedReportContext.objects.get_or_create(report=instance)
