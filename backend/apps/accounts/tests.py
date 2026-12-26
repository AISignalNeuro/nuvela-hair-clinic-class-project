from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.core.testing import PASSWORD, clear_sms, make_user, test_settings

from .models import OtpCode, OtpPurpose
from .tokens import email_verification_token

User = get_user_model()


@test_settings
class RegistrationAndEmailVerificationTests(TestCase):
    def test_register_creates_patient_logs_in_and_sends_verification_mail(self):
        response = self.client.post(
            reverse("accounts:register"),
            {"full_name": "Ada Patient", "email": "Ada@Example.com", "phone": "", "locale": "en", "password1": "Very-Secret-77", "password2": "Very-Secret-77", "accept_terms": "on"},
        )
        self.assertRedirects(response, reverse("accounts:verification_sent"))
        user = User.objects.get(email="ada@example.com")
        self.assertEqual(user.role, "PATIENT")
        self.assertFalse(user.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/verify/email/", mail.outbox[0].body)
        self.assertEqual(int(self.client.session["_auth_user_id"] != ""), 1)

    def test_register_rejects_duplicate_email_and_mismatched_passwords(self):
        make_user(email="taken@example.com")
        response = self.client.post(
            reverse("accounts:register"),
            {"full_name": "X Y", "email": "TAKEN@example.com", "password1": "Very-Secret-77", "password2": "other-Secret-77", "accept_terms": "on", "locale": "en"},
        )
        form = response.context["form"]
        self.assertIn("email", form.errors)
        self.assertIn("password2", form.errors)

    def test_verification_link_confirms_email_once(self):
        user = make_user(verified=False)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = email_verification_token.make_token(user)
        url = reverse("accounts:verify_email", args=[uid, token])
        self.assertRedirects(self.client.get(url), reverse("dashboard:home"), fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        # The token is bound to the verification state, so it cannot be reused.
        self.assertEqual(self.client.get(url).status_code, 400)

    def test_invalid_verification_link(self):
        self.assertEqual(self.client.get(reverse("accounts:verify_email", args=["bad", "bad-token"])).status_code, 400)


@test_settings
class LoginAndSessionTests(TestCase):
    def test_remember_me_keeps_session_for_14_days(self):
        user = make_user()
        self.client.post(reverse("accounts:login"), {"username": user.email, "password": PASSWORD, "remember_me": "on"})
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def test_without_remember_me_session_ends_with_browser(self):
        user = make_user()
        self.client.post(reverse("accounts:login"), {"username": user.email, "password": PASSWORD})
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.session["login_method"], "password")

    def test_login_with_phone_number_and_password(self):
        user = make_user(phone="+905551112233")
        response = self.client.post(reverse("accounts:login"), {"username": "0555 111 22 33", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(user.pk))

    def test_failed_login_is_logged_to_security_log(self):
        with self.assertLogs("nuvela.security", level="WARNING") as logs:
            self.client.post(reverse("accounts:login"), {"username": "nobody@example.com", "password": "wrong-password"})
        self.assertTrue(any("Login failed" in line for line in logs.output))


@test_settings
class SmsCodeTests(TestCase):
    def setUp(self):
        self.sms = clear_sms()

    @mock.patch.object(OtpCode, "new_code", return_value="123456")
    def test_phone_login_creates_verified_patient(self, _):
        self.client.post(reverse("accounts:login_phone"), {"phone": "+44 7700 900123"})
        self.assertEqual(len(self.sms), 1)
        self.assertIn("123456", self.sms[0]["text"])
        response = self.client.post(reverse("accounts:login_phone_verify"), {"code": "123456"})
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(phone="+447700900123")
        self.assertEqual(user.role, "PATIENT")
        self.assertTrue(user.phone_verified)
        self.assertEqual(self.client.session["login_method"], "sms")

    @mock.patch.object(OtpCode, "new_code", return_value="123456")
    def test_wrong_code_is_rejected_and_code_locks_after_max_attempts(self, _):
        OtpCode.objects.issue("+905321234567", OtpPurpose.LOGIN)
        otp = OtpCode.objects.get()
        for _ in range(settings.OTP["MAX_ATTEMPTS"]):
            self.assertFalse(otp.check_code("000000"))
        self.assertFalse(otp.check_code("123456"))  # correct code, but no attempts left
        self.assertIsNone(OtpCode.objects.latest_usable("+905321234567", OtpPurpose.LOGIN))

    def test_codes_are_stored_hashed_and_throttled(self):
        from .managers import OtpThrottled

        for _ in range(settings.OTP["MAX_PER_WINDOW"]):
            otp, code = OtpCode.objects.issue("+905320000099", OtpPurpose.LOGIN)
            self.assertNotEqual(otp.code_hash, code)
        with self.assertRaises(OtpThrottled):
            OtpCode.objects.issue("+905320000099", OtpPurpose.LOGIN)

    @mock.patch.object(OtpCode, "new_code", return_value="654321")
    def test_signed_in_user_verifies_phone(self, _):
        user = make_user(verified=False, phone=None)
        self.client.force_login(user)
        self.client.post(reverse("accounts:verify_phone"), {"action": "send", "phone": "+905339998877"})
        self.client.post(reverse("accounts:verify_phone"), {"action": "verify", "code": "654321"})
        user.refresh_from_db()
        self.assertEqual(user.phone, "+905339998877")
        self.assertTrue(user.phone_verified and user.is_verified)


@test_settings
class UserManagerAndRoleTests(TestCase):
    def test_role_querysets(self):
        make_user("PATIENT")
        make_user("DOCTOR")
        make_user("RECEPTIONIST", is_active=False)
        self.assertEqual(User.objects.patients().count(), 1)
        self.assertEqual(User.objects.doctors().count(), 1)
        self.assertEqual(User.objects.clinic_staff().active().count(), 1)

    def test_role_group_and_permissions_follow_role(self):
        user = make_user("PATIENT")
        self.assertTrue(user.groups.filter(name="Patient").exists())
        self.assertTrue(user.has_perm("appointments.add_appointment"))
        self.assertFalse(user.has_perm("appointments.manage_appointments"))
        user.role = "RECEPTIONIST"
        user.save()
        user = User.objects.get(pk=user.pk)  # clear the permission cache
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Receptionist"])
        self.assertTrue(user.has_perm("appointments.manage_appointments"))

    def test_create_superuser_is_admin(self):
        admin = User.objects.create_superuser("root@example.com", PASSWORD, full_name="Root")
        self.assertEqual(admin.role, "ADMIN")
        self.assertTrue(admin.is_staff and admin.is_superuser and admin.email_verified)

    def test_profile_email_change_requires_new_verification(self):
        user = make_user()
        self.client.force_login(user)
        self.client.post(reverse("accounts:profile"), {"full_name": user.full_name, "email": "new@example.com", "phone": user.phone, "locale": "tr"})
        user.refresh_from_db()
        self.assertEqual(user.email, "new@example.com")
        self.assertFalse(user.email_verified)
        self.assertEqual(len(mail.outbox), 1)
