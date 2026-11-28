"""Authentication endpoints.

Token placement is the security decision here:

* the access token goes to JavaScript memory, never localStorage — anything in
  localStorage is readable by any injected script;
* the refresh token goes into an HttpOnly cookie, which JavaScript cannot read
  at all, scoped to /api/v1/auth/ so it is not sent with ordinary API calls;
* rotation is on with blacklist-after-rotation, so a stolen refresh token is
  usable at most once and its reuse is detectable.
"""

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.models import Role, User
from accounts.serializers import (
    LoginSerializer,
    MeSerializer,
    UserSummarySerializer,
)
from core.permissions import HasAction


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


class LoginView(TokenObtainPairView):
    """POST /api/v1/auth/login/ -> access token in the body, refresh in a cookie."""

    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    # 5 attempts per minute per IP. django-axes then locks the account for 30
    # minutes after 5 failures — rate limiting and lockout are different jobs.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        refresh = response.data.pop("refresh", None)
        if refresh:
            _set_refresh_cookie(response, refresh)
        return response


class RefreshView(APIView):
    """POST /api/v1/auth/refresh/ -> a fresh access token, rotating the refresh cookie."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=None, responses={200: dict})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME) or request.data.get("refresh")
        if not raw:
            return Response(
                {"detail": "No refresh token supplied.", "code": "no_refresh", "fields": {}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        try:
            token = RefreshToken(raw)  # raises if expired, tampered or blacklisted
            access = str(token.access_token)
            new_refresh = _rotate(token)
        except TokenError as exc:
            return Response(
                {"detail": str(exc), "code": "token_invalid", "fields": {}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        response = Response({"access": access})
        _set_refresh_cookie(response, str(new_refresh))
        return response


def _rotate(token: RefreshToken) -> RefreshToken:
    """Retire the presented refresh token and mint its replacement.

    The user is read from the token's own claim: this endpoint runs without
    authentication classes, so the cookie is the only identity on the request.
    """
    from accounts.models import User

    if not settings.SIMPLE_JWT.get("ROTATE_REFRESH_TOKENS"):
        return token
    if settings.SIMPLE_JWT.get("BLACKLIST_AFTER_ROTATION"):
        token.blacklist()
    user = User.objects.get(pk=token[settings.SIMPLE_JWT["USER_ID_CLAIM"]], is_active=True)
    return RefreshToken.for_user(user)


class LogoutView(APIView):
    """POST /api/v1/auth/logout/ -> blacklist the refresh token and clear the cookie."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME) or request.data.get("refresh")
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass  # already expired or blacklisted — logout is idempotent
        response = Response(status=status.HTTP_204_NO_CONTENT)
        response.delete_cookie(
            settings.REFRESH_COOKIE_NAME,
            path=settings.REFRESH_COOKIE_PATH,
            samesite=settings.REFRESH_COOKIE_SAMESITE,
        )
        return response


class MeView(APIView):
    """GET /api/v1/me/ -> role, actions and menus. The frontend's source of truth."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: MeSerializer})
    def get(self, request):
        return Response(MeSerializer(request.user).data)


class AssignableUserViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """GET /api/v1/users/?role=TECHNICIAN — who a task can be assigned to.

    Not in the original endpoint list, but the assign-a-site-visit screen needs
    a dropdown of technicians and a team leader with no task history has no
    other way to populate one. Deliberately narrow: only the roles that make
    assignments can call it, and the response is id, name, email and role —
    never phone numbers or anything else that would make it a staff directory.
    """

    serializer_class = UserSummarySerializer
    permission_classes = [IsAuthenticated, HasAction]
    required_action = "user.list_assignable"
    pagination_class = None
    ASSIGNABLE_ROLES = (Role.TECHNICIAN, Role.TEAM_LEADER)

    def get_queryset(self):
        qs = User.objects.filter(is_active=True, role__in=self.ASSIGNABLE_ROLES)
        requested = self.request.query_params.get("role")
        if requested in self.ASSIGNABLE_ROLES:
            qs = qs.filter(role=requested)
        return qs.order_by("full_name")
