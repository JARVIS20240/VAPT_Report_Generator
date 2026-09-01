"""URL configuration for AI Assist endpoints."""
from django.urls import path

from .views import (
    AdminAICallListView,
    AIExecutiveSummaryView,
    AIGenerateCaptionView,
    AIGenerateFindingView,
    AIPolishDescriptionView,
    AIRecommendationsView,
    AISuggestTitleView,
)

urlpatterns = [
    path("ai/recommendations", AIRecommendationsView.as_view(), name="ai-recommendations"),
    path("ai/polish-description", AIPolishDescriptionView.as_view(), name="ai-polish-description"),
    path("ai/suggest-title", AISuggestTitleView.as_view(), name="ai-suggest-title"),
    path("ai/executive-summary", AIExecutiveSummaryView.as_view(), name="ai-executive-summary"),
    path("ai/generate-finding", AIGenerateFindingView.as_view(), name="ai-generate-finding"),
    path("ai/generate-caption", AIGenerateCaptionView.as_view(), name="ai-generate-caption"),
    path("admin/ai-calls", AdminAICallListView.as_view(), name="admin-ai-calls"),
    path("ai/calls", AdminAICallListView.as_view(), name="ai-calls"),
]

