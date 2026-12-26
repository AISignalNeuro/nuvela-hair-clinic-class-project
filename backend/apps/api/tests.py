import json
from unittest import mock

from django.test import TestCase

from apps.accounts.models import OtpCode
from apps.appointments.models import Appointment, Lead
from apps.core.testing import at, make_doctor, make_service, make_user, test_settings
from apps.journal.models import Faq

from .http import issue_access_token

API = "/api/v1"


def bearer(user):
    return {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(user)}"}


@test_settings
class ApiTestCase(TestCase):
    def post(self, path, body, **headers):
        return self.client.post(f"{API}{path}", data=json.dumps(body), content_type="application/json", **headers)


class ContentApiTests(ApiTestCase):
    def test_health(self):
        data = self.client.get(f"{API}/health").json()
        self.assertEqual((data["status"], data["database"], data["framework"]), ("ok", "ok", "django"))

    def test_services_are_localized_with_english_fallback(self):
        make_service(slug="sapphire-fue")
        tr = self.client.get(f"{API}/services", {"lang": "tr"}).json()["data"][0]
        self.assertEqual((tr["slug"], tr["locale"]), ("sapphire-fue", "tr"))
        self.assertTrue(tr["title"].startswith("Hizmet"))
        ar = self.client.get(f"{API}/services", HTTP_ACCEPT_LANGUAGE="ar").json()["data"][0]
        self.assertEqual(ar["locale"], "en")  # no Arabic copy → English
        self.assertEqual(self.client.get(f"{API}/services/missing").status_code, 404)

    def test_faqs_fall_back_to_english(self):
        Faq.objects.create(locale="en", category="general", question="Why Turkey?", answer="Because.")
        self.assertEqual(self.client.get(f"{API}/faqs", {"lang": "ar"}).json()["data"][0]["question"], "Why Turkey?")

    def test_doctors_slots_and_pagination_meta(self):
        doctor = make_doctor()
        listing = self.client.get(f"{API}/doctors", {"q": "test", "limit": 1}).json()
        self.assertEqual(listing["meta"]["total"], 1)
        day = at(2).date().isoformat()
        slots = self.client.get(f"{API}/doctors/{doctor.slug}/slots", {"date": day}).json()["data"]["slots"]
        self.assertEqual(len(slots), 16)
        self.assertEqual(self.client.get(f"{API}/doctors/{doctor.slug}/slots", {"date": "x"}).status_code, 422)


class BookingApiTests(ApiTestCase):
    def test_anonymous_consultation_request(self):
        make_service(slug="dhi-hair-transplant")
        response = self.post("/appointments", {"fullName": "Web Visitor", "phone": "05321234567", "email": "v@example.com", "serviceSlug": "dhi-hair-transplant", "contactChannel": "phone", "preferredDate": "2027-01-15", "previousTransplant": False, "locale": "tr"})
        self.assertEqual(response.status_code, 201)
        appointment = Appointment.objects.get(reference=response.json()["data"]["reference"])
        self.assertEqual((appointment.phone, appointment.contact_channel, appointment.locale, appointment.status), ("+905321234567", "PHONE", "tr", "PENDING"))

    def test_validation_errors_use_422_with_field_list(self):
        response = self.post("/appointments", {"fullName": "A", "phone": "1"})
        self.assertEqual(response.status_code, 422)
        fields = {e["field"] for e in response.json()["errors"]}
        self.assertTrue({"full_name", "phone"} <= fields)
        self.assertEqual(self.client.post(f"{API}/appointments", data="{bad", content_type="application/json").status_code, 400)

    def test_signed_in_patient_books_a_slot_and_lists_it(self):
        doctor = make_doctor()
        patient = make_user()
        start = at(3, 9, 30)
        response = self.post("/appointments", {"fullName": "Pat Patient", "phone": patient.phone, "doctorSlug": doctor.slug, "startsAt": start.isoformat()}, **bearer(patient))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["data"]["status"], "CONFIRMED")
        again = self.post("/appointments", {"fullName": "Quinn Other", "phone": "+905320000777", "doctorSlug": doctor.slug, "startsAt": start.isoformat()}, **bearer(make_user()))
        self.assertEqual(again.status_code, 409)
        mine = self.client.get(f"{API}/appointments/my", **bearer(patient)).json()["data"]
        self.assertEqual((len(mine), mine[0]["doctorSlug"]), (1, doctor.slug))
        cancel = self.post(f"/appointments/{mine[0]['reference']}/cancel", {"reason": "sick"}, **bearer(patient))
        self.assertEqual(cancel.json()["data"]["status"], "CANCELED")

    def test_booking_a_slot_requires_sign_in(self):
        doctor = make_doctor()
        response = self.post("/appointments", {"fullName": "Pat Guest", "phone": "+905320000001", "doctorSlug": doctor.slug, "startsAt": at(3, 10).isoformat()})
        self.assertEqual(response.status_code, 401)

    def test_my_appointments_requires_token(self):
        self.assertEqual(self.client.get(f"{API}/appointments/my").status_code, 401)
        self.assertEqual(self.client.get(f"{API}/appointments/my", HTTP_AUTHORIZATION="Bearer nonsense").status_code, 401)

    def test_contact(self):
        response = self.post("/contact", {"fullName": "Anna", "email": "ANNA@example.com", "subject": "travel", "message": "Transfer from SAW?"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Lead.objects.get().email, "anna@example.com")


class AuthApiTests(ApiTestCase):
    @mock.patch.object(OtpCode, "new_code", return_value="111222")
    def test_otp_login_me_refresh_rotation_and_logout(self, _):
        sent = self.post("/auth/request-otp", {"phone": "+905551234567"}).json()["data"]
        self.assertEqual((sent["sent"], sent["devCode"]), (True, "111222"))
        self.assertEqual(self.post("/auth/verify-otp", {"phone": "+905551234567", "code": "000000"}).status_code, 401)
        session = self.post("/auth/verify-otp", {"phone": "+905551234567", "code": "111222"}).json()["data"]
        self.assertEqual(session["user"]["role"], "PATIENT")
        me = self.client.get(f"{API}/auth/me", HTTP_AUTHORIZATION=f"Bearer {session['accessToken']}").json()["data"]
        self.assertTrue(me["phoneVerified"])
        updated = self.client.patch(f"{API}/auth/me", data=json.dumps({"fullName": "Phone User"}), content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {session['accessToken']}").json()["data"]
        self.assertEqual(updated["fullName"], "Phone User")
        rotated = self.post("/auth/refresh", {"refreshToken": session["refreshToken"]}).json()["data"]
        self.assertNotEqual(rotated["refreshToken"], session["refreshToken"])
        self.assertEqual(self.post("/auth/refresh", {"refreshToken": session["refreshToken"]}).status_code, 401)  # single use
        self.post("/auth/logout", {"refreshToken": rotated["refreshToken"]})
        self.assertEqual(self.post("/auth/refresh", {"refreshToken": rotated["refreshToken"]}).status_code, 401)

    def test_password_login_and_register(self):
        user = make_user("RECEPTIONIST", email="staff@example.com")
        self.assertEqual(self.post("/auth/login", {"email": "staff@example.com", "password": "wrong-password"}).status_code, 401)
        ok = self.post("/auth/login", {"email": "staff@example.com", "password": "Str0ng-pass-123"}).json()["data"]
        self.assertEqual(ok["user"]["id"], str(user.pk))
        created = self.post("/auth/register", {"fullName": "New Person", "email": "new@example.com", "password": "Long-enough-1"})
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.post("/auth/register", {"fullName": "Again", "email": "NEW@example.com", "password": "Long-enough-1"}).status_code, 409)

    def test_google_not_configured(self):
        self.assertEqual(self.post("/auth/google", {"idToken": "x" * 30}).status_code, 501)


class AdminApiTests(ApiTestCase):
    def test_roles_are_enforced(self):
        self.assertEqual(self.client.get(f"{API}/admin/stats").status_code, 403)
        self.assertEqual(self.client.get(f"{API}/admin/stats", **bearer(make_user())).status_code, 403)
        stats = self.client.get(f"{API}/admin/stats", **bearer(make_user("RECEPTIONIST"))).json()["data"]
        self.assertIn("appointments", stats)
        self.assertEqual(self.client.get(f"{API}/admin/users", **bearer(make_user("RECEPTIONIST"))).status_code, 403)
        self.assertEqual(self.client.get(f"{API}/admin/users", **bearer(make_user("ADMIN"))).status_code, 200)

    def test_staff_updates_appointment_status(self):
        request = Appointment.objects.create_with_reference(full_name="A", phone="+905320000000", status="PENDING")
        response = self.client.patch(f"{API}/admin/appointments/{request.pk}", data=json.dumps({"status": "CONFIRMED", "adminNote": "Called back"}), content_type="application/json", **bearer(make_user("RECEPTIONIST")))
        self.assertEqual(response.json()["data"]["status"], "CONFIRMED")
        self.assertEqual(response.json()["data"]["adminNote"], "Called back")

    def test_editor_manages_faq(self):
        headers = bearer(make_user("EDITOR"))
        created = self.post("/admin/faqs", {"locale": "en", "category": "travel", "question": "Do you pick me up?", "answer": "Yes, from both airports."}, **headers)
        self.assertEqual(created.status_code, 201)
        faq_id = created.json()["data"]["id"]
        self.assertEqual(self.client.delete(f"{API}/admin/faqs/{faq_id}", **headers).status_code, 204)
        self.assertFalse(Faq.objects.exists())
