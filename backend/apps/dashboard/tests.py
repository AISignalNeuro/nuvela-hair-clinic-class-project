from django.test import TestCase
from django.urls import reverse

from apps.appointments import services
from apps.appointments.models import Lead
from apps.core.testing import at, make_doctor, make_user, test_settings
from apps.doctors.models import WorkingHour

AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest", "HTTP_ACCEPT": "application/json"}


@test_settings
class DashboardAccessTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.patient = make_user()
        self.visit = services.book_visit(patient=self.patient, doctor=self.doctor, starts_at=at(2, 10))

    def test_each_role_is_sent_to_its_dashboard(self):
        expected = {
            self.patient: "dashboard:patient",
            self.doctor.user: "dashboard:doctor",
            make_user("RECEPTIONIST"): "dashboard:staff",
            make_user("ADMIN"): "dashboard:staff",
            make_user("EDITOR"): "dashboard:editor",
        }
        for user, name in expected.items():
            self.client.force_login(user)
            self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse(name), fetch_redirect_response=False)

    def test_dashboards_are_restricted(self):
        self.client.force_login(self.patient)
        for name in ["dashboard:staff", "dashboard:doctor", "dashboard:users", "dashboard:editor", "dashboard:leads"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        receptionist = make_user("RECEPTIONIST")
        self.client.force_login(receptionist)
        self.assertEqual(self.client.get(reverse("dashboard:staff")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:users")).status_code, 403)  # only admins manage users

    def test_anonymous_users_go_to_login(self):
        response = self.client.get(reverse("dashboard:staff"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_patient_dashboard_lists_own_visits(self):
        self.client.force_login(self.patient)
        response = self.client.get(reverse("dashboard:patient"))
        self.assertEqual(list(response.context["upcoming"]), [self.visit])

    def test_doctor_sees_patient_info_only_for_own_patients(self):
        self.client.force_login(self.doctor.user)
        self.assertEqual(self.client.get(reverse("dashboard:patient_info", args=[self.patient.pk])).status_code, 200)
        other_doctor = make_doctor()
        self.client.force_login(other_doctor.user)
        self.assertEqual(self.client.get(reverse("dashboard:patient_info", args=[self.patient.pk])).status_code, 404)


@test_settings
class AjaxStatusTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.visit = services.book_visit(patient=make_user(), doctor=self.doctor, starts_at=at(2, 10))
        self.url = reverse("dashboard:appointment_status", args=[self.visit.reference])

    def test_doctor_completes_own_visit_with_fetch(self):
        self.client.force_login(self.doctor.user)
        data = self.client.post(self.url, {"status": "COMPLETED"}, **AJAX).json()
        self.assertEqual((data["ok"], data["status"], data["next"]), (True, "COMPLETED", []))

    def test_invalid_transition_returns_400_json(self):
        self.client.force_login(self.doctor.user)
        response = self.client.post(self.url, {"status": "PENDING"}, **AJAX)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_other_doctor_and_patient_are_forbidden(self):
        for user in [make_doctor().user, make_user()]:
            self.client.force_login(user)
            self.assertEqual(self.client.post(self.url, {"status": "CANCELED"}, **AJAX).status_code, 403)
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, "CONFIRMED")

    def test_receptionist_updates_lead_with_fetch(self):
        lead = Lead.objects.create_with_reference(full_name="A", email="a@example.com", message="Hello there")
        self.client.force_login(make_user("RECEPTIONIST"))
        data = self.client.post(reverse("dashboard:lead_status", args=[lead.pk]), {"status": "CONTACTED"}, **AJAX).json()
        self.assertEqual(data["status"], "CONTACTED")


@test_settings
class StaffAndDoctorToolsTests(TestCase):
    def test_staff_list_filters_and_paginates(self):
        doctor = make_doctor()
        for hour in range(9, 17):
            services.book_visit(patient=make_user(), doctor=doctor, starts_at=at(2, hour))
        self.client.force_login(make_user("RECEPTIONIST"))
        response = self.client.get(reverse("dashboard:staff"), {"status": "CONFIRMED", "kind": "visits"})
        page = response.context["page_obj"]
        self.assertEqual(page.paginator.count, 8)
        self.assertEqual(len(page.object_list), 8)
        self.assertEqual(self.client.get(reverse("dashboard:staff"), {"status": "CANCELED"}).context["page_obj"].paginator.count, 0)

    def test_doctor_edits_working_hours_and_overlaps_are_rejected(self):
        doctor = make_doctor(all_week=False)
        self.client.force_login(doctor.user)
        base = {"action": "hours", "working_hours-TOTAL_FORMS": "2", "working_hours-INITIAL_FORMS": "0", "working_hours-MIN_NUM_FORMS": "0", "working_hours-MAX_NUM_FORMS": "1000"}
        rows = {
            "working_hours-0-weekday": "0", "working_hours-0-start_time": "09:00", "working_hours-0-end_time": "12:00", "working_hours-0-slot_minutes": "30", "working_hours-0-is_active": "on",
            "working_hours-1-weekday": "0", "working_hours-1-start_time": "11:00", "working_hours-1-end_time": "15:00", "working_hours-1-slot_minutes": "30", "working_hours-1-is_active": "on",
        }
        response = self.client.post(reverse("dashboard:doctor_schedule"), {**base, **rows})
        self.assertContains(response, "overlap")
        rows["working_hours-1-start_time"] = "13:00"
        self.client.post(reverse("dashboard:doctor_schedule"), {**base, **rows})
        self.assertEqual(WorkingHour.objects.filter(doctor=doctor).count(), 2)

    def test_admin_changes_role_but_not_own(self):
        admin = make_user("ADMIN")
        target = make_user()
        self.client.force_login(admin)
        self.client.post(reverse("dashboard:users"), {"user": target.pk, "role": "RECEPTIONIST", "is_active": "on"})
        target.refresh_from_db()
        self.assertEqual(target.role, "RECEPTIONIST")
        self.client.post(reverse("dashboard:users"), {"user": admin.pk, "role": "PATIENT", "is_active": "on"})
        admin.refresh_from_db()
        self.assertEqual(admin.role, "ADMIN")
