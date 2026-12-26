from django.apps import AppConfig


class AppointmentsConfig(AppConfig):
    """Booking doctor slots, consultation requests, cancellation, reminders and contact messages."""

    name = "apps.appointments"
    label = "appointments"
    verbose_name = "Appointments"
