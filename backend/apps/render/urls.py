from django.urls import path
from . import views

urlpatterns = [
    path("reports/<int:report_id>/preview/", views.ReportPreviewView.as_view(), name="report-preview"),
    path("tasks/<str:task_id>/", views.TaskStatusView.as_view(), name="task-status"),
]
