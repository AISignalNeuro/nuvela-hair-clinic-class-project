from datetime import timedelta

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.core.testing import at, make_doctor, make_service, make_user, test_settings

from .models import DayOff, Doctor, Review, Specialty
from .scheduling import all_slots, calendar_days, free_slots


@test_settings
class SlotCalculationTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor(slot_minutes=60)

    def test_slots_follow_working_hours(self):
        day = (timezone.localdate() + timedelta(days=3))
        slots = free_slots(self.doctor, day)
        self.assertEqual(len(slots), 8)  # 09:00-17:00 in 60-minute slots
        self.assertEqual(slots[0].label, "09:00")
        self.assertEqual(slots[-1].label, "16:00")

    def test_booked_canceled_and_days_off(self):
        start = at(3, 10)
        patient = make_user()
        Appointment.objects.create_with_reference(patient=patient, doctor=self.doctor, starts_at=start, ends_at=start + timedelta(hours=1), full_name="A", phone="+1", status="CONFIRMED")
        Appointment.objects.create_with_reference(patient=patient, doctor=self.doctor, starts_at=at(3, 11), ends_at=at(3, 12), full_name="A", phone="+1", status="CANCELED")
        labels = [s.label for s in free_slots(self.doctor, start.date())]
        self.assertNotIn("10:00", labels)
        self.assertIn("11:00", labels)  # canceled visits free the slot again
        DayOff.objects.create(doctor=self.doctor, date=start.date())
        self.assertEqual(free_slots(self.doctor, start.date()), [])

    def test_no_slots_in_the_past_or_outside_booking_window(self):
        earliest = timezone.now() + timedelta(minutes=settings.BOOKING["MIN_LEAD_MINUTES"])
        self.assertTrue(all(slot.start >= earliest for slot in free_slots(self.doctor, timezone.localdate())))
        self.assertEqual(free_slots(self.doctor, timezone.localdate() - timedelta(days=1)), [])
        self.assertEqual(free_slots(self.doctor, timezone.localdate() + timedelta(days=settings.BOOKING["MAX_DAYS_AHEAD"] + 1)), [])

    def test_inactive_blocks_and_non_bookable_doctor(self):
        day = timezone.localdate() + timedelta(days=2)
        self.doctor.working_hours.filter(weekday=day.weekday()).update(is_active=False)
        self.assertEqual(all_slots(self.doctor, day), [])
        self.doctor.accepts_appointments = False
        self.assertEqual(free_slots(self.doctor, day + timedelta(days=1)), [])

    def test_calendar_days_counts_free_slots(self):
        days = calendar_days(self.doctor, 5)
        self.assertEqual(len(days), 5)
        self.assertEqual(days[2]["free"], 8)

    def test_slots_json_endpoint_for_ajax(self):
        day = (timezone.localdate() + timedelta(days=4)).isoformat()
        data = self.client.get(reverse("doctors:slots", args=[self.doctor.slug]), {"date": day}).json()
        self.assertEqual(data["date"], day)
        self.assertEqual(len(data["slots"]), 8)
        self.assertEqual(self.client.get(reverse("doctors:slots", args=[self.doctor.slug]), {"date": "nope"}).status_code, 400)


@test_settings
class DoctorSearchAndRatingTests(TestCase):
    def setUp(self):
        self.aras = make_doctor("Dr. Selin Aras")
        self.demir = make_doctor("Dr. Leyla Demir")
        prp, _ = Specialty.objects.get_or_create(slug="regenerative", defaults={"name": "PRP & mesotherapy"})
        self.demir.specialties.add(prp)

    def test_search_by_name_and_specialty(self):
        self.assertEqual(list(Doctor.objects.search("aras")), [self.aras])
        self.assertEqual(list(Doctor.objects.search("PRP")), [self.demir])
        self.assertEqual(list(Doctor.objects.search("", "regenerative")), [self.demir])
        self.assertEqual(Doctor.objects.search("", "hair-transplant").count(), 2)

    def test_with_rating_ignores_hidden_reviews(self):
        patient = make_user()
        Review.objects.create(doctor=self.aras, patient=patient, rating=5)
        Review.objects.create(doctor=self.aras, patient=patient, rating=3)
        Review.objects.create(doctor=self.aras, patient=patient, rating=1, is_published=False)
        doctor = Doctor.objects.with_rating().get(pk=self.aras.pk)
        self.assertEqual(doctor.rating_count, 2)
        self.assertAlmostEqual(doctor.rating_avg, 4.0)
        self.assertEqual(Doctor.objects.with_rating().get(pk=self.demir.pk).rating_count, 0)

    def test_list_page_search_is_paginated_and_remembered_in_session(self):
        response = self.client.get(reverse("doctors:list"), {"q": "Demir"})
        self.assertEqual(list(response.context["doctors"]), [self.demir])
        self.assertEqual(self.client.session["doctor_search"]["q"], "Demir")
        # Coming back without parameters reopens the last search.
        self.assertEqual(list(self.client.get(reverse("doctors:list")).context["doctors"]), [self.demir])

    def test_recently_viewed_doctors_are_kept_in_session(self):
        self.client.get(self.aras.get_absolute_url())
        self.client.get(self.demir.get_absolute_url())
        self.assertEqual(self.client.session["recent_doctors"], [self.demir.slug, self.aras.slug])

    def test_detail_page_shows_calendar_and_map(self):
        response = self.client.get(self.aras.get_absolute_url())
        self.assertContains(response, "data-calendar")
        self.assertContains(response, "data-map")


@test_settings
class ReviewTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.patient = make_user()
        self.visit = Appointment.objects.create_with_reference(
            patient=self.patient, doctor=self.doctor, starts_at=at(-2), ends_at=at(-2, 11), full_name="P", phone="+1", status="COMPLETED"
        )

    def test_patient_reviews_completed_visit_once(self):
        self.client.force_login(self.patient)
        url = reverse("doctors:review", args=[self.visit.reference])
        self.assertRedirects(self.client.post(url, {"rating": 5, "comment": "Great"}), self.doctor.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(Review.objects.get().appointment, self.visit)
        self.client.post(url, {"rating": 1})
        self.assertEqual(Review.objects.count(), 1)

    def test_cannot_review_unfinished_or_someone_elses_visit(self):
        self.visit.status = "CONFIRMED"
        self.visit.save()
        self.client.force_login(self.patient)
        self.client.post(reverse("doctors:review", args=[self.visit.reference]), {"rating": 5})
        self.client.force_login(make_user())
        self.client.post(reverse("doctors:review", args=[self.visit.reference]), {"rating": 5})
        self.assertFalse(Review.objects.exists())

    def test_service_link(self):
        service = make_service()
        self.doctor.services.add(service)
        self.assertIn(self.doctor, service.doctors.bookable())
