from django import forms
from django.contrib.auth import get_user_model

from apps.appointments.models import AppointmentStatus
from apps.doctors.models import Doctor


class AppointmentFilterForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, widget=forms.TextInput(attrs={"placeholder": "Reference, name, phone, e-mail", "type": "search"}))
    status = forms.ChoiceField(choices=[("", "All statuses"), *AppointmentStatus.choices], required=False)
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.bookable(), required=False, empty_label="All doctors")
    day = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    kind = forms.ChoiceField(choices=[("", "Visits & requests"), ("visits", "Doctor visits"), ("requests", "Website requests")], required=False)


class UserAccessForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ["role", "is_active"]
