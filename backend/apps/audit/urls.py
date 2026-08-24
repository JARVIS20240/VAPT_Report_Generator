"""
Audit Log URL configuration (Phase 8, Piece 8.4).
"""
from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("audit", views.AuditLogListView.as_view(), name="audit-list"),
    path("audit/", views.AuditLogListView.as_view(), name="audit-list-slash"),
]
