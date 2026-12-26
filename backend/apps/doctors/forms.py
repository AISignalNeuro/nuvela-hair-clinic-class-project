from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from apps.clinic.models import Service

from .models import DayOff, Doctor, Review, Specialty, WorkingHour

LANGUAGE_CHOICES = [("en", "English"), ("tr", "Turkish"), ("ar", "Arabic"), ("de", "German"), ("fr", "French"), ("fa", "Persian")]


class DoctorSearchForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Name or specialty", widget=forms.TextInput(attrs={"placeholder": "e.g. Aras, PRP, beard", "type": "search"}))
    specialty = forms.ModelChoiceField(queryset=Specialty.objects.all(), required=False, to_field_name="slug", empty_label="All specialties")


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(choices=[(i, f"{i} ★") for i in range(5, 0, -1)], coerce=int, widget=forms.RadioSelect, label="Your rating")

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        labels = {"comment": "Your experience (optional)"}
        widgets = {"comment": forms.Textarea(attrs={"rows": 3, "maxlength": 1500})}


class DoctorProfileForm(forms.ModelForm):
    """What a doctor may edit about themselves ("define profile and specialty")."""

    languages = forms.MultipleChoiceField(choices=LANGUAGE_CHOICES, widget=forms.CheckboxSelectMultiple, required=False)
    role = forms.CharField(max_length=120, label="Title / role (English)")
    bio = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), label="Short biography (English)")

    class Meta:
        model = Doctor
        fields = ["title", "years_experience", "languages", "specialties", "services", "consultation_fee", "office_address", "latitude", "longitude", "accepts_appointments"]
        widgets = {"specialties": forms.CheckboxSelectMultiple, "services": forms.CheckboxSelectMultiple}
        labels = {"services": "Treatments I perform", "consultation_fee": "Consultation fee (EUR, 0 = free)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        services = Service.objects.active().with_translations("en")
        self.fields["services"].queryset = services
        self.fields["services"].label_from_instance = lambda s: s.tr("en").title if s.tr("en") else s.slug
        translation = self.instance.translations.filter(locale="en").first() if self.instance.pk else None
        if translation:
            self.fields["role"].initial = translation.role
            self.fields["bio"].initial = translation.bio

    def save(self, commit=True):
        doctor = super().save(commit=commit)
        if commit:
            doctor.translations.update_or_create(locale="en", defaults={"role": self.cleaned_data["role"], "bio": self.cleaned_data["bio"]})
        return doctor


class WorkingHourForm(forms.ModelForm):
    class Meta:
        model = WorkingHour
        fields = ["weekday", "start_time", "end_time", "slot_minutes", "is_active"]
        widgets = {"start_time": forms.TimeInput(attrs={"type": "time"}), "end_time": forms.TimeInput(attrs={"type": "time"})}

    def clean(self):
        data = super().clean()
        start, end = data.get("start_time"), data.get("end_time")
        if start and end and end <= start:
            self.add_error("end_time", "End time must be after the start time.")
        return data


class BaseWorkingHourFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        blocks = []
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or form.cleaned_data.get("DELETE") or not form.cleaned_data:
                continue
            data = form.cleaned_data
            if data.get("start_time") and data.get("end_time"):
                blocks.append((data["weekday"], data["start_time"], data["end_time"]))
        blocks.sort()
        for (day_a, _, end_a), (day_b, start_b, _) in zip(blocks, blocks[1:]):
            if day_a == day_b and start_b < end_a:
                raise forms.ValidationError("Two working-hour blocks overlap on the same day.")


WorkingHourFormSet = inlineformset_factory(Doctor, WorkingHour, form=WorkingHourForm, formset=BaseWorkingHourFormSet, extra=1, can_delete=True)


class DayOffForm(forms.ModelForm):
    class Meta:
        model = DayOff
        fields = ["date", "reason"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, doctor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.doctor = doctor

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day < timezone.localdate():
            raise forms.ValidationError("Choose today or a future date.")
        if self.doctor and self.doctor.days_off.filter(date=day).exists():
            raise forms.ValidationError("This day is already marked as off.")
        return day
