from django.urls import path
from . import views

urlpatterns = [
    path("reports/<int:report_id>/preview/", views.ReportPreviewView.as_view(), name="report-preview"),
    path("reports/<int:report_id>/export/", views.ReportExportView.as_view(), name="report-export"),
    path("reports/<int:report_id>/export", views.ReportExportView.as_view(), name="report-export-noslash"),
    path("tasks/<str:task_id>/", views.TaskStatusView.as_view(), name="task-status"),
    path("reports/download-pdf/", views.ReportDownloadPDFView.as_view(), name="report-download-pdf"),
]
