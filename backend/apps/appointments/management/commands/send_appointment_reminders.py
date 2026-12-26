"""Sends e-mail/SMS reminders for visits starting within the next 24 hours.

Run it periodically (cron / Task Scheduler), e.g. every 15 minutes:
    python manage.py send_appointment_reminders
"""
import logging

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.appointments.models import Appointment
from apps.appointments.services import send_reminder

logger = logging.getLogger("nuvela.appointments")


class Command(BaseCommand):
    help = "Send reminders for appointments that start soon."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=settings.BOOKING["REMINDER_HOURS"])

    def handle(self, *args, hours, **options):
        due = Appointment.objects.due_for_reminder(hours).select_related("doctor")
        sent = sum(1 for appointment in due if send_reminder(appointment))
        logger.info("Reminder run: %s sent (window %sh)", sent, hours)
        self.stdout.write(self.style.SUCCESS(f"{sent} reminder(s) sent."))
