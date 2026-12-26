from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """Role dashboards: patient, doctor (schedule, profile, patients), staff, admin users, editor."""

    name = "apps.dashboard"
    label = "dashboard"
    verbose_name = "Dashboards"
