from django.conf import settings
from django.core.management import call_command
from django.test import TestCase

from apps.clinic.models import Service
from apps.core.testing import make_service, test_settings
from apps.doctors.models import Doctor

from .models import SiteSetting
from .utils import make_reference, normalize_phone


class UtilsTests(TestCase):
    def test_normalize_phone(self):
        self.assertEqual(normalize_phone("0532 123 45 67"), "+905321234567")
        self.assertEqual(normalize_phone("5321234567"), "+905321234567")
        self.assertEqual(normalize_phone("0044 7700 900123"), "+447700900123")
        self.assertIsNone(normalize_phone("123"))

    def test_reference_format(self):
        ref = make_reference("NV")
        self.assertRegex(ref, r"^NV-\d{2}[A-Z2-9]{5}$")


@test_settings
class LanguageCookieAndLoggingTests(TestCase):
    def test_lang_parameter_sets_cookie_and_cookie_is_used_later(self):
        make_service()
        response = self.client.get("/treatments/", {"lang": "tr"})
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "tr")
        self.assertEqual(response.context["content_locale"], "tr")
        self.assertEqual(self.client.get("/treatments/").context["content_locale"], "tr")

    def test_arabic_pages_are_right_to_left(self):
        response = self.client.get("/", {"lang": "ar"})
        self.assertContains(response, 'dir="rtl"')

    def test_every_request_is_logged(self):
        with self.assertLogs("nuvela.requests", level="INFO") as logs:
            self.client.get("/journal/faq/")
        self.assertTrue(any("GET /journal/faq/ 200" in line for line in logs.output))

    def test_custom_404_page(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)


@test_settings
class SeedCommandTests(TestCase):
    def test_seed_loads_content_and_is_idempotent(self):
        call_command("seed_demo", "--no-demo", verbosity=0)
        call_command("seed_demo", "--no-demo", verbosity=0)
        self.assertEqual(Service.objects.count(), 7)
        self.assertEqual(Service.objects.get(slug="sapphire-fue").translations.count(), 3)
        self.assertEqual(Doctor.objects.bookable().count(), 3)
        self.assertEqual(SiteSetting.objects.current().data["shortName"], "Nuvela")
