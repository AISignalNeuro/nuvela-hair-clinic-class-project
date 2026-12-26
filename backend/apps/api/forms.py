"""Django forms that validate JSON request bodies (camelCase keys are converted to snake_case)."""
import re

from django import forms
from django.utils.dateparse import parse_date, parse_datetime

from apps.appointments.models import AppointmentStatus, LeadStatus, LeadSubject
from apps.core.models import Locale
from apps.journal.models import Faq, Testimonial

LOCALES = Locale.choices


def snake_case(data):
    return {re.sub(r"(?<!^)([A-Z])", r"_\1", key).lower(): value for key, value in data.items()}


class LooseDateField(forms.DateField):
    """Accepts "2026-12-01" or a full ISO datetime and keeps the date part."""

    def to_python(self, value):
        if value in self.empty_values:
            return None
        if isinstance(value, str):
            parsed = parse_date(value[:10])
            if parsed:
                return parsed
        return super().to_python(value)


class IsoDateTimeField(forms.Field):
    def to_python(self, value):
        if value in self.empty_values:
            return None
        parsed = parse_datetime(str(value))
        if parsed is None:
            raise forms.ValidationError("Use an ISO date-time, e.g. 2026-12-01T10:30:00+03:00.")
        return parsed


class AppointmentApiForm(forms.Form):
    full_name = forms.CharField(min_length=2, max_length=120)
    phone = forms.CharField(min_length=7, max_length=24)
    email = forms.EmailField(required=False)
    country = forms.RegexField(regex=r"^[A-Za-z]{2}$", required=False)
    service_slug = forms.CharField(max_length=80, required=False)
    contact_channel = forms.ChoiceField(choices=[("whatsapp", "WhatsApp"), ("phone", "Phone"), ("email", "E-mail")], required=False)
    preferred_date = LooseDateField(required=False)
    companions = forms.IntegerField(min_value=0, max_value=5, required=False)
    airport = forms.ChoiceField(choices=[("IST", "IST"), ("SAW", "SAW"), ("unknown", "unknown")], required=False)
    concern = forms.CharField(max_length=40, required=False)
    hair_loss_duration = forms.CharField(max_length=20, required=False)
    previous_transplant = forms.NullBooleanField(required=False)
    note = forms.CharField(max_length=2000, required=False)
    source = forms.CharField(max_length=40, required=False)
    locale = forms.ChoiceField(choices=LOCALES, required=False)
    # Optional: book a doctor's free slot directly (signed-in patients)
    doctor_slug = forms.CharField(max_length=80, required=False)
    starts_at = IsoDateTimeField(required=False)

    def clean(self):
        data = super().clean()
        if bool(data.get("doctor_slug")) != bool(data.get("starts_at")):
            raise forms.ValidationError("doctorSlug and startsAt must be sent together.")
        return data


class LeadApiForm(forms.Form):
    full_name = forms.CharField(min_length=2, max_length=120)
    email = forms.EmailField()
    phone = forms.CharField(min_length=7, max_length=24, required=False)
    subject = forms.ChoiceField(choices=LeadSubject.choices, required=False)
    message = forms.CharField(min_length=5, max_length=4000)
    locale = forms.ChoiceField(choices=LOCALES, required=False)


class PhoneApiForm(forms.Form):
    phone = forms.CharField(min_length=7, max_length=24)


class VerifyOtpApiForm(PhoneApiForm):
    code = forms.RegexField(regex=r"^\d{6}$", error_messages={"invalid": "Code must be 6 digits"})


class PasswordLoginApiForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(min_length=8, max_length=128)


class RegisterApiForm(forms.Form):
    full_name = forms.CharField(min_length=2, max_length=120)
    email = forms.EmailField()
    password = forms.CharField(min_length=8, max_length=128)
    phone = forms.CharField(min_length=7, max_length=24, required=False)
    locale = forms.ChoiceField(choices=LOCALES, required=False)


class RefreshApiForm(forms.Form):
    refresh_token = forms.CharField(min_length=20)


class GoogleApiForm(forms.Form):
    id_token = forms.CharField(min_length=20)


class UpdateMeApiForm(forms.Form):
    full_name = forms.CharField(min_length=2, max_length=120, required=False)
    email = forms.EmailField(required=False)
    locale = forms.ChoiceField(choices=LOCALES, required=False)


class CancelApiForm(forms.Form):
    reason = forms.CharField(max_length=255, required=False)


class AppointmentUpdateApiForm(forms.Form):
    status = forms.ChoiceField(choices=AppointmentStatus.choices, required=False)
    admin_note = forms.CharField(max_length=4000, required=False)


class LeadUpdateApiForm(forms.Form):
    status = forms.ChoiceField(choices=LeadStatus.choices)


class UserUpdateApiForm(forms.Form):
    role = forms.ChoiceField(choices=[("ADMIN", "ADMIN"), ("EDITOR", "EDITOR"), ("DOCTOR", "DOCTOR"), ("RECEPTIONIST", "RECEPTIONIST"), ("PATIENT", "PATIENT")], required=False)
    is_active = forms.NullBooleanField(required=False)


class DefaultsMixin:
    """JSON bodies may omit optional fields; fill the model defaults before validation."""

    defaults = {}

    def __init__(self, data=None, *args, **kwargs):
        if data is not None:
            data = {**self.defaults, **data}
        super().__init__(data, *args, **kwargs)


class FaqApiForm(DefaultsMixin, forms.ModelForm):
    defaults = {"sort_order": 0, "is_active": True}

    class Meta:
        model = Faq
        fields = ["locale", "category", "question", "answer", "sort_order", "is_active"]


class TestimonialApiForm(DefaultsMixin, forms.ModelForm):
    defaults = {"sort_order": 0, "is_published": True, "rating": 5, "country": "", "service_slug": ""}

    class Meta:
        model = Testimonial
        fields = ["locale", "patient_name", "country", "rating", "service_slug", "content", "is_published", "sort_order"]

    def clean_rating(self):
        rating = self.cleaned_data["rating"]
        if not 1 <= rating <= 5:
            raise forms.ValidationError("Rating must be between 1 and 5.")
        return rating
