from django.apps import AppConfig


class ApiConfig(AppConfig):
    """REST API v1 (JSON + JWT) for the React frontend; reuses the other apps' models and services."""

    name = "apps.api"
    label = "api"
    verbose_name = "REST API"
