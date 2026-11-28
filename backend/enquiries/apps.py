from django.apps import AppConfig


class EnquiriesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "enquiries"

    def ready(self) -> None:
        from enquiries import signals  # noqa: F401  (dashboard cache invalidation)
