"""Booking rules used by the website, the dashboards and the JSON API."""
import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.notifications import send_sms, send_templated_email
from apps.doctors.models import Doctor
from apps.doctors.scheduling import find_free_slot

from .models import Appointment, AppointmentStatus, Lead

logger = logging.getLogger("nuvela.appointments")


class BookingError(Exception):
    pass


def book_visit(*, patient, doctor, starts_at, service=None, note="", contact_channel="EMAIL", locale="en", source="portal"):
    """Books a free slot for a signed-in patient and sends the confirmation by e-mail and SMS."""
    with transaction.atomic():
        # Lock the doctor row so two requests cannot pass the free-slot check at the same time.
        doctor = Doctor.objects.select_for_update().get(pk=doctor.pk)
        slot = find_free_slot(doctor, starts_at)
        if slot is None:
            raise BookingError("This time is no longer available. Please choose another slot.")
        if patient.appointments.upcoming().filter(doctor=doctor).exists():
            raise BookingError("You already have an upcoming appointment with this doctor.")
        try:
            appointment = Appointment.objects.create_with_reference(
                patient=patient,
                doctor=doctor,
                service=service,
                starts_at=slot.start,
                ends_at=slot.end,
                status=AppointmentStatus.CONFIRMED,
                full_name=patient.display_name,
                phone=patient.phone or "",
                email=patient.email or "",
                contact_channel=contact_channel,
                note=note,
                locale=locale,
                source=source,
            )
        except IntegrityError as error:  # the unique (doctor, starts_at) constraint
            raise BookingError("This time was just booked by someone else. Please choose another slot.") from error
    logger.info("Visit booked ref=%s doctor=%s at=%s patient=%s", appointment.reference, doctor.slug, slot.start.isoformat(), patient.pk)
    send_confirmation(appointment)
    return appointment


def create_request(*, data, user=None):
    """Consultation request from the website wizard / quick form (no time slot yet)."""
    appointment = Appointment.objects.create_with_reference(patient=user, status=AppointmentStatus.PENDING, **data)
    logger.info("Consultation request ref=%s user=%s", appointment.reference, getattr(user, "pk", None))
    if appointment.email:
        send_templated_email(appointment.email, f"We received your request {appointment.reference}", "emails/request_received", {"appointment": appointment})
    return appointment


def change_status(appointment, status, *, by, note=""):
    if not appointment.can_transition_to(status):
        raise BookingError(f"Cannot change status from {appointment.status} to {status}.")
    previous = appointment.status
    appointment.status = status
    fields = ["status", "updated_at"]
    if status == AppointmentStatus.CANCELED:
        appointment.canceled_at = timezone.now()
        appointment.cancel_reason = note[:255]
        fields += ["canceled_at", "cancel_reason"]
    elif note:
        appointment.staff_note = (appointment.staff_note + "\n" + note).strip()
        fields.append("staff_note")
    appointment.save(update_fields=fields)
    logger.info("Appointment %s: %s → %s by user=%s", appointment.reference, previous, status, getattr(by, "pk", None))
    if status == AppointmentStatus.CANCELED:
        notify(appointment, "emails/appointment_canceled", f"Appointment {appointment.reference} canceled")
    elif status == AppointmentStatus.CONFIRMED and appointment.confirmation_sent_at is None:
        send_confirmation(appointment)
    return appointment


def cancel(appointment, *, by, reason=""):
    if not appointment.can_cancel(by):
        raise BookingError("This appointment can no longer be canceled online. Please call the clinic.")
    return change_status(appointment, AppointmentStatus.CANCELED, by=by, note=reason or "Canceled by patient")


def notify(appointment, template, subject):
    context = {"appointment": appointment}
    sent_mail = send_templated_email(appointment.email, subject, template, context) if appointment.email else False
    when = timezone.localtime(appointment.starts_at).strftime("%d %b %H:%M") if appointment.starts_at else ""
    text = f"Nuvela: {subject}. {appointment.doctor or ''} {when}. Ref {appointment.reference}".strip()
    sent_sms = send_sms(appointment.phone, text) if appointment.phone else False
    return sent_mail or sent_sms


def send_confirmation(appointment):
    if notify(appointment, "emails/appointment_confirmed", f"Appointment confirmed · {appointment.reference}"):
        appointment.confirmation_sent_at = timezone.now()
        appointment.save(update_fields=["confirmation_sent_at"])


def send_reminder(appointment):
    if notify(appointment, "emails/appointment_reminder", f"Reminder: your visit {appointment.reference}"):
        appointment.reminder_sent_at = timezone.now()
        appointment.save(update_fields=["reminder_sent_at"])
        return True
    return False


def create_lead(**data):
    lead = Lead.objects.create_with_reference(**data)
    logger.info("Contact message ref=%s subject=%s", lead.reference, lead.subject)
    return lead
