"""
Dashboard URL configuration (Phase 8, Pieces 8.2 & 8.3).
"""
from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/me", views.DashboardMeView.as_view(), name="dashboard-me"),
    path("dashboard/me/", views.DashboardMeView.as_view(), name="dashboard-me-slash"),
    path("dashboard/team", views.DashboardTeamView.as_view(), name="dashboard-team"),
    path("dashboard/team/", views.DashboardTeamView.as_view(), name="dashboard-team-slash"),
]
