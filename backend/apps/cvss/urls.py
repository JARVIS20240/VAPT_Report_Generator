from django.urls import path

from .views import CvssParseView, CvssScoreView

urlpatterns = [
    path("cvss/score", CvssScoreView.as_view(), name="cvss-score"),
    path("cvss/parse", CvssParseView.as_view(), name="cvss-parse"),
]
