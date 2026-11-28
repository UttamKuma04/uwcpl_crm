from django.urls import include, path
from rest_framework.routers import DefaultRouter

from fieldwork.views import (
    SitePhotoPresignView,
    SitePhotoRegisterView,
    SiteReportViewSet,
    SiteTaskViewSet,
)

router = DefaultRouter()
router.register("tasks", SiteTaskViewSet, basename="task")
router.register("site-reports", SiteReportViewSet, basename="site-report")

urlpatterns = [
    # Declared before the router so the literal paths win over any lookup.
    path("site-photos/presign/", SitePhotoPresignView.as_view(), name="site-photo-presign"),
    path("site-photos/", SitePhotoRegisterView.as_view(), name="site-photo-register"),
    path("", include(router.urls)),
]
