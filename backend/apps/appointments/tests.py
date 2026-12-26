from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import at, clear_sms, make_doctor, make_service, make_user, test_settings

from . import services
from .models import Appointment, Lead


@test_settings
class BookingTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.service = make_service()
        self.doctor.services.add(self.service)
        self.patient = make_user()
        self.start = at(2, 10)
        self.sms = clear_sms()

    def book_url(self):
        return reverse("appointments:book", args=[self.doctor.slug])

    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(self.book_url(), {"start": self.start.isoformat()})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_unverified_user_must_verify_first(self):
        self.client.force_login(make_user(verified=False))
        response = self.client.get(self.book_url(), {"start": self.start.isoformat()})
        self.assertRedirects(response, reverse("accounts:verify_required"))

    def test_patient_books_free_slot_and_gets_email_and_sms(self):
        self.client.force_login(self.patient)
        page = self.client.get(self.book_url(), {"start": self.start.isoformat()})
        self.assertEqual(page.context["slot"].start, self.start)
        response = self.client.post(
            self.book_url(), {"starts_at": self.start.isoformat(), "service": self.service.pk, "contact_channel": "EMAIL", "note": "First visit", "accept": "on"}
        )
        appointment = Appointment.objects.get()
        self.assertRedirects(response, appointment.get_absolute_url())
        self.assertEqual(appointment.status, "CONFIRMED")
        self.assertEqual(appointment.ends_at - appointment.starts_at, timedelta(minutes=30))
        self.assertTrue(appointment.reference.startswith("NV-"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(appointment.reference, mail.outbox[0].body)
        self.assertEqual(len(self.sms), 1)
        self.assertIsNotNone(appointment.confirmation_sent_at)

    def test_slot_cannot_be_booked_twice(self):
        services.book_visit(patient=self.patient, doctor=self.doctor, starts_at=self.start)
        with self.assertRaises(services.BookingError):
            services.book_visit(patient=make_user(), doctor=self.doctor, starts_at=self.start)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_time_outside_working_hours_is_rejected(self):
        with self.assertRaises(services.BookingError):
            services.book_visit(patient=self.patient, doctor=self.doctor, starts_at=at(2, 20))

    def test_only_one_upcoming_visit_per_doctor(self):
        services.book_visit(patient=self.patient, doctor=self.doctor, starts_at=self.start)
        with self.assertRaises(services.BookingError):
            services.book_visit(patient=self.patient, doctor=self.doctor, starts_at=at(3, 11))

    def test_doctors_cannot_book(self):
        self.client.force_login(self.doctor.user)
        self.assertEqual(self.client.get(self.book_url(), {"start": self.start.isoformat()}).status_code, 403)


@test_settings
class CancelAndStatusTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.patient = make_user()
        self.visit = services.book_visit(patient=self.patient, doctor=self.doctor, starts_at=at(3, 10))

    def test_patient_cancels_more_than_12_hours_before(self):
        self.client.force_login(self.patient)
        self.client.post(reverse("appointments:cancel", args=[self.visit.reference]), {"reason": "Flight changed"})
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, "CANCELED")
        self.assertEqual(self.visit.cancel_reason, "Flight changed")
        self.assertIsNotNone(self.visit.canceled_at)

    def test_patient_cannot_cancel_close_to_the_visit_but_staff_can(self):
        soon = timezone.now() + timedelta(hours=5)
        Appointment.objects.filter(pk=self.visit.pk).update(starts_at=soon, ends_at=soon + timedelta(minutes=30))
        self.visit.refresh_from_db()
        self.assertFalse(self.visit.can_cancel(self.patient))
        with self.assertRaises(services.BookingError):
            services.cancel(self.visit, by=self.patient)
        reception = make_user("RECEPTIONIST")
        self.assertTrue(self.visit.can_cancel(reception))

    def test_other_patients_cannot_see_the_appointment(self):
        self.client.force_login(make_user())
        self.assertEqual(self.client.get(self.visit.get_absolute_url()).status_code, 404)

    def test_status_transitions(self):
        with self.assertRaises(services.BookingError):
            services.change_status(self.visit, "PENDING", by=self.doctor.user)
        services.change_status(self.visit, "COMPLETED", by=self.doctor.user)
        with self.assertRaises(services.BookingError):
            services.change_status(self.visit, "CANCELED", by=self.doctor.user)

    def test_queryset_helpers(self):
        self.assertEqual(list(Appointment.objects.upcoming()), [self.visit])
        self.assertEqual(list(Appointment.objects.for_patient(self.patient)), [self.visit])
        self.assertEqual(list(Appointment.objects.for_doctor(self.doctor).on_day(self.visit.starts_at.date())), [self.visit])
        self.assertEqual(Appointment.objects.status_counts(), {"CONFIRMED": 1})


@test_settings
class ReminderCommandTests(TestCase):
    def test_reminders_are_sent_once_for_visits_within_24_hours(self):
        doctor = make_doctor()
        patient = make_user()
        soon = timezone.now() + timedelta(hours=20)
        later = timezone.now() + timedelta(days=3)
        near = Appointment.objects.create_with_reference(patient=patient, doctor=doctor, starts_at=soon, ends_at=soon + timedelta(minutes=30), full_name="A", phone="+905320000000", email="a@example.com", status="CONFIRMED")
        Appointment.objects.create_with_reference(patient=patient, doctor=doctor, starts_at=later, ends_at=later + timedelta(minutes=30), full_name="A", phone="+905320000000", status="CONFIRMED")
        out = StringIO()
        call_command("send_appointment_reminders", stdout=out)
        self.assertIn("1 reminder", out.getvalue())
        near.refresh_from_db()
        self.assertIsNotNone(near.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        call_command("send_appointment_reminders", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 1)


@test_settings
class PublicFormTests(TestCase):
    def test_consultation_request_without_account(self):
        service = make_service()
        response = self.client.post(
            reverse("appointments:request"),
            {"full_name": "Guest Person", "phone": "+44 7700 900111", "email": "guest@example.com", "country": "gb", "service": service.pk, "contact_channel": "WHATSAPP", "note": "Hi", "accept": "on"},
        )
        self.assertContains(response, "We received your request")
        request = Appointment.objects.get()
        self.assertEqual((request.status, request.country, request.phone, request.patient), ("PENDING", "GB", "+447700900111", None))
        self.assertEqual(len(mail.outbox), 1)

    def test_contact_form_creates_lead_with_reference(self):
        response = self.client.post(reverse("appointments:contact"), {"full_name": "Anna", "email": "anna@example.com", "subject": "pricing", "message": "How much is DHI?"})
        self.assertRedirects(response, reverse("appointments:contact"))
        lead = Lead.objects.get()
        self.assertTrue(lead.reference.startswith("MSG-"))
        self.assertEqual(lead.status, "NEW")

    def test_contact_form_validation(self):
        response = self.client.post(reverse("appointments:contact"), {"full_name": "A", "email": "not-an-email", "subject": "other", "message": "x"})
        self.assertEqual(set(response.context["form"].errors), {"email", "message"})
