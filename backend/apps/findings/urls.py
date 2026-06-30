"""URL conf for findings — all paths are nested under /api/reports/{rid}/."""
from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path(
        "reports/<int:report_id>/findings/",
        views.ReportFindingsView.as_view(),
        name="report-findings",
    ),
    path(
        "reports/<int:report_id>/findings/reorder/",
        views.ReportFindingsReorderView.as_view(),
        name="report-findings-reorder",
    ),
    path(
        "reports/<int:report_id>/findings/<int:fid>/",
        views.FindingDetailView.as_view(),
        name="finding-detail",
    ),
    path(
        "reports/<int:report_id>/findings/<int:fid>/screenshots/",
        views.FindingScreenshotsView.as_view(),
        name="finding-screenshots",
    ),
    path(
        "reports/<int:report_id>/findings/<int:fid>/screenshots/reorder/",
        views.FindingScreenshotsReorderView.as_view(),
        name="finding-screenshots-reorder",
    ),
    path(
        "reports/<int:report_id>/findings/<int:fid>/screenshots/<int:ssid>/",
        views.ScreenshotDetailView.as_view(),
        name="screenshot-detail",
    ),
]
