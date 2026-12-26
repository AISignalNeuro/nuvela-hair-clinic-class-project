from django import forms
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.clinic.models import Service
from apps.core.utils import normalize_phone

from .models import Appointment, AppointmentStatus, ContactChannel, Lead


class BookingForm(forms.Form):
    """Books one free slot of a doctor (the slot comes from the calendar)."""

    starts_at = forms.CharField(widget=forms.HiddenInput)
    service = forms.ModelChoiceField(queryset=Service.objects.none(), required=False, empty_label="General consultation", label="Treatment")
    contact_channel = forms.ChoiceField(choices=ContactChannel.choices, initial=ContactChannel.WHATSAPP, label="How should we contact you?")
    note = forms.CharField(widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Anything the doctor should know (optional)"}), required=False, max_length=2000, label="Note")
    accept = forms.BooleanField(label="I agree that the clinic may contact me about this appointment.")

    def __init__(self, *args, doctor=None, locale="en", **kwargs):
        super().__init__(*args, **kwargs)
        services = doctor.services.active() if doctor is not None else Service.objects.active()
        self.fields["service"].queryset = services.with_translations(locale)
        self.fields["service"].label_from_instance = lambda s: s.tr(locale).title if s.tr(locale) else s.slug

    def clean_starts_at(self):
        value = parse_datetime(self.cleaned_data["starts_at"] or "")
        if value is None:
            raise forms.ValidationError("Please choose a time from the calendar.")
        if timezone.is_naive(value):
            value = timezone.make_aware(value)
        return value


class CancelForm(forms.Form):
    reason = forms.CharField(max_length=255, required=False, label="Reason (optional)", widget=forms.TextInput(attrs={"placeholder": "e.g. travel plans changed"}))


class StatusForm(forms.Form):
    """Used by dashboards (also through fetch/AJAX) to move an appointment to its next status."""

    status = forms.ChoiceField(choices=AppointmentStatus.choices)
    note = forms.CharField(max_length=500, required=False)


class ConsultationRequestForm(forms.ModelForm):
    """Free consultation request without choosing a doctor (same data as the website wizard)."""

    accept = forms.BooleanField(label="I agree to be contacted about my request.")

    class Meta:
        model = Appointment
        fields = ["full_name", "phone", "email", "country", "service", "preferred_date", "contact_channel", "note"]
        labels = {"full_name": "Full name", "country": "Country code (e.g. GB)", "preferred_date": "Preferred travel date", "note": "Your message"}
        widgets = {
            "preferred_date": forms.DateInput(attrs={"type": "date"}),
            "note": forms.Textarea(attrs={"rows": 4}),
            "country": forms.TextInput(attrs={"maxlength": 2, "placeholder": "GB"}),
        }

    def __init__(self, *args, locale="en", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = Service.objects.active().with_translations(locale)
        self.fields["service"].label_from_instance = lambda s: s.tr(locale).title if s.tr(locale) else s.slug
        self.fields["service"].empty_label = "Not sure yet"

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        if not phone:
            raise forms.ValidationError("Please enter a valid phone number, e.g. +44 7700 900000.")
        return phone

    def clean_country(self):
        return (self.cleaned_data.get("country") or "").strip().upper()

    def clean_preferred_date(self):
        value = self.cleaned_data.get("preferred_date")
        if value and value < timezone.localdate():
            raise forms.ValidationError("Please choose a date in the future.")
        return value


class ContactForm(forms.ModelForm):
    class Meta:
        model = Lead
        fields = ["full_name", "email", "phone", "subject", "message"]
        labels = {"full_name": "Full name", "phone": "Phone (optional)"}
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean_phone(self):
        value = self.cleaned_data.get("phone")
        if not value:
            return ""
        phone = normalize_phone(value)
        if not phone:
            raise forms.ValidationError("Please enter a valid phone number.")
        return phone

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if len(message) < 5:
            raise forms.ValidationError("Please write a little more.")
        return message
