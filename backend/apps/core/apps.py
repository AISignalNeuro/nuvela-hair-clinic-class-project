from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared building blocks: base models, site settings, media, middleware, notifications."""

    name = "apps.core"
    label = "core"
    verbose_name = "Core"
