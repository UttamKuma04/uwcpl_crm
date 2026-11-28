"""Root URL configuration.

Every API route lives under /api/v1/ — versioned from day one so Part 2's
mobile app can be built against a contract that will not move under it.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import healthz, readyz

admin.site.site_header = "UWCPL CRM administration"
admin.site.site_title = "UWCPL CRM"
admin.site.index_title = "Price Master, routing rules and reference data"

api_v1 = [
    path("", include("accounts.urls")),
    path("", include("catalog.urls")),
    path("", include("enquiries.urls")),
    path("", include("fieldwork.urls")),
    path("", include("quotations.urls")),
    path("", include("followups.urls")),
    path("", include("dashboard.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("healthz", healthz, name="healthz"),
    path("readyz", readyz, name="readyz"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
