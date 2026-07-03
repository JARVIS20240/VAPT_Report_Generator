from django.urls import path
from apps.enrichment.views import CveEnrichmentView, EpssEnrichmentView, CweView

urlpatterns = [
    path("enrich/cve/<str:cve_id>", CveEnrichmentView.as_view(), name="enrich-cve"),
    path("enrich/epss/<str:cve_id>", EpssEnrichmentView.as_view(), name="enrich-epss"),
    path("enrich/cwe/<str:cwe_id>", CweView.as_view(), name="enrich-cwe"),
]
