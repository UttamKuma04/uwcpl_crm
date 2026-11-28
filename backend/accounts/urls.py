from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts.views import (
    AssignableUserViewSet,
    LoginView,
    LogoutView,
    MeView,
    RefreshView,
)

router = DefaultRouter()
router.register("users", AssignableUserViewSet, basename="assignable-user")

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="me"),
    path("", include(router.urls)),
]
