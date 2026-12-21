from django.apps import AppConfig


class DataConfig(AppConfig):
    """Every Wild Hound database table (one module per domain). Feature apps hold logic and API views."""
    name = "apps.data"
    label = "data"
    verbose_name = "Wild Hound data"
    default_auto_field = "django.db.models.BigAutoField"
