from django.apps import AppConfig


class DoctorsConfig(AppConfig):
    """Doctor profiles and specialties, weekly working hours, free slots and reviews."""

    name = "apps.doctors"
    label = "doctors"
    verbose_name = "Doctors"
