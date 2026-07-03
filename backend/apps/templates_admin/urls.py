from rest_framework.routers import DefaultRouter
from .views import ReportTemplateViewSet

router = DefaultRouter()
router.register(r'templates', ReportTemplateViewSet, basename='template')

urlpatterns = router.urls
