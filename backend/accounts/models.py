"""Users and roles.

One user table serves both applications: the web CRM (Part 1) and the field
team's mobile app (Part 2) authenticate against the same rows with the same JWT
scheme. That is why TECHNICIAN exists as a sixth role alongside the brief's
five web roles — recorded as an assumption in the README.
"""

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class Role(models.TextChoices):
    SALES = "SALES", "Sales"
    TEAM_LEADER = "TEAM_LEADER", "Team Leader"
    DESIGN_MANAGER = "DESIGN_MANAGER", "Design Manager"
    ACCOUNTS = "ACCOUNTS", "Accounts"
    ADMIN = "ADMIN", "Admin"
    # Added for Part 2: the mobile app logs in "using the same users".
    TECHNICIAN = "TECHNICIAN", "Technician"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra):
        if not email:
            raise ValueError("A user must have an email address.")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra):
        extra.setdefault("role", Role.SALES)
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email: str, password: str | None = None, **extra):
        extra.setdefault("role", Role.ADMIN)
        extra["is_staff"] = True
        extra["is_superuser"] = True
        return self._create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    # `user` is a reserved word in PostgreSQL. The table is app_user so that
    # psql and other tooling do not need the name quoted everywhere.
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SALES)
    is_active = models.BooleanField(default=True)
    # is_staff gates the Django admin, which is where Price Master and routing
    # rules are edited. Only ADMIN users are seeded with it.
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "app_user"
        ordering = ["full_name"]
        indexes = [models.Index(fields=["role"], name="user_role_idx")]

    def __str__(self) -> str:
        return f"{self.full_name} <{self.email}> ({self.get_role_display()})"

    def get_short_name(self) -> str:
        return self.full_name.split(" ")[0] if self.full_name else self.email
