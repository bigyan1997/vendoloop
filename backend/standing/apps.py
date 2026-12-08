from django.apps import AppConfig


class StandingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "standing"
    verbose_name = "Standing orders"

    def ready(self):
        from . import receivers  # noqa: F401  (connects the signal listeners)
