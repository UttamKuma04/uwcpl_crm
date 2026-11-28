from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.models import User
from core.permissions import actions_for, menus_for


class UserSummarySerializer(serializers.ModelSerializer):
    """The shape every other serializer uses when it needs to name a person."""

    class Meta:
        model = User
        fields = ["id", "full_name", "email", "role"]
        read_only_fields = fields


class MeSerializer(serializers.ModelSerializer):
    """What the frontend builds its routes and menu from.

    Returning the resolved action list keeps authorisation in one place: the
    React guard reads this, instead of a role -> menu map hard-coded in
    TypeScript that would drift from core/permissions.py.
    """

    actions = serializers.SerializerMethodField()
    menus = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "role", "actions", "menus"]

    def get_actions(self, obj: User) -> list[str]:
        return actions_for(obj.role)

    def get_menus(self, obj: User) -> list[str]:
        return menus_for(obj.role)


class LoginSerializer(TokenObtainPairSerializer):
    """Adds the user payload so login is one request, not login + /me/."""

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = MeSerializer(self.user).data
        return data
