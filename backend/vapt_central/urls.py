"""Top-level URL conf. Per-app URLs get mounted under /api/."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", health, name="health"),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.clients.urls")),
    path("api/", include("apps.render.urls")),
    path("api/", include("apps.reports.urls")),
    path("api/", include("apps.findings.urls")),
    path("api/", include("apps.cvss.urls")),
    path("api/", include("apps.enrichment.urls")),
    path("api/", include("apps.dashboard.urls")),
    path("api/", include("apps.audit.urls")),
    path("api/", include("apps.ai.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
