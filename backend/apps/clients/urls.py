from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=False)
router.register(r"clients", views.ClientViewSet, basename="client")
router.register(r"projects", views.ProjectViewSet, basename="project")

urlpatterns = router.urls
