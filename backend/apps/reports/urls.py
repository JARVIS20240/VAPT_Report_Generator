from rest_framework.routers import DefaultRouter

from . import views

from django.urls import path

router = DefaultRouter(trailing_slash=False)
router.register(r"reports", views.ReportViewSet, basename="report")

urlpatterns = router.urls + [
    path("reports/<int:report_id>/context/", views.ReportContextViewSet.as_view({"get": "retrieve", "patch": "partial_update"}), name="report-context"),
    path("reports/<int:report_id>/context/draft/", views.ReportContextViewSet.as_view({"put": "draft"}), name="report-context-draft"),
    path("reports/<int:report_id>/context/finalize/", views.ReportContextViewSet.as_view({"put": "finalize"}), name="report-context-finalize"),
]
