from django.apps import AppConfig


class ClinicConfig(AppConfig):
    """Treatments, packages and before/after gallery (content in EN/TR/AR)."""

    name = "apps.clinic"
    label = "clinic"
    verbose_name = "Clinic content"
