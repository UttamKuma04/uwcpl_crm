from django.urls import include, path
from rest_framework.routers import DefaultRouter

from catalog.views import LookupsView, PriceMasterViewSet

router = DefaultRouter()
router.register("price-master", PriceMasterViewSet, basename="price-master")

urlpatterns = [
    path("lookups/", LookupsView.as_view(), name="lookups"),
    path("", include(router.urls)),
]
