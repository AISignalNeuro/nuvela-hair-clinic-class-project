from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from apps.core.utils import normalize_phone

from .models import User


def clean_phone_value(value, *, exclude_user=None):
    if not value:
        return None
    phone = normalize_phone(value)
    if not phone:
        raise forms.ValidationError("Please enter a valid phone number, e.g. +90 532 000 00 00.")
    taken = User.objects.filter(phone=phone)
    if exclude_user is not None:
        taken = taken.exclude(pk=exclude_user.pk)
    if taken.exists():
        raise forms.ValidationError("This phone number is already registered.")
    return phone


class RegisterForm(forms.ModelForm):
    """Patient sign-up with e-mail + password (phone optional, can be verified by SMS later)."""

    password1 = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Repeat password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    accept_terms = forms.BooleanField(label="I agree to the privacy policy and to be contacted about my request.")

    class Meta:
        model = User
        fields = ["full_name", "email", "phone", "locale"]
        labels = {"full_name": "Full name", "email": "E-mail", "phone": "Mobile phone (optional)", "locale": "Preferred language"}
        widgets = {"email": forms.EmailInput(attrs={"autocomplete": "email"}), "phone": forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "+90 532 000 00 00"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["full_name"].required = True
        self.fields["email"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this e-mail already exists. Try signing in.")
        return email

    def clean_phone(self):
        return clean_phone_value(self.cleaned_data.get("phone"))

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        elif p1:
            candidate = User(email=data.get("email"), full_name=data.get("full_name", ""))
            try:
                password_validation.validate_password(p1, candidate)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        user.role = "PATIENT"
        user.provider = "PASSWORD"
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="E-mail or phone", widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}))
    remember_me = forms.BooleanField(label="Keep me signed in for 14 days", required=False, initial=True)

    error_messages = {
        "invalid_login": "Incorrect e-mail/phone or password.",
        "inactive": "This account has been disabled.",
    }


class PhoneForm(forms.Form):
    phone = forms.CharField(label="Mobile phone", max_length=24, widget=forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "+90 532 000 00 00"}))

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        if not phone:
            raise forms.ValidationError("Please enter a valid phone number, e.g. +90 532 000 00 00.")
        return phone


class CodeForm(forms.Form):
    code = forms.RegexField(
        label="6-digit code",
        regex=r"^\d{6}$",
        error_messages={"invalid": "The code has 6 digits."},
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "maxlength": 6}),
    )


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "email", "phone", "locale"]
        labels = {"full_name": "Full name", "email": "E-mail", "phone": "Mobile phone", "locale": "Preferred language"}

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower() or None
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this e-mail.")
        return email

    def clean_phone(self):
        return clean_phone_value(self.cleaned_data.get("phone"), exclude_user=self.instance)

    def clean(self):
        data = super().clean()
        if not data.get("email") and not data.get("phone"):
            raise forms.ValidationError("Keep at least an e-mail address or a phone number.")
        return data
