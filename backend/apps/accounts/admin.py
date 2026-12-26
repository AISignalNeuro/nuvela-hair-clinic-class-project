from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import OtpCode, RefreshToken, User


class UserAddForm(forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Repeat password", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["email", "phone", "full_name", "role"]

    def clean(self):
        data = super().clean()
        if data.get("password1") != data.get("password2"):
            self.add_error("password2", "The two passwords do not match.")
        if not data.get("email") and not data.get("phone"):
            raise forms.ValidationError("Enter an e-mail address or a phone number.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = UserAddForm
    ordering = ["-date_joined"]
    list_display = ["display_name", "email", "phone", "role", "is_active", "email_verified_at", "phone_verified_at", "date_joined"]
    list_filter = ["role", "is_active", "provider", "locale"]
    search_fields = ["full_name", "email", "phone"]
    readonly_fields = ["date_joined", "updated_at", "last_login"]
    fieldsets = (
        (None, {"fields": ("email", "phone", "password")}),
        ("Profile", {"fields": ("full_name", "avatar_url", "locale", "provider", "google_id")}),
        ("Role & access", {"fields": ("role", "is_active", "is_superuser", "groups", "user_permissions")}),
        ("Verification", {"fields": ("email_verified_at", "phone_verified_at")}),
        ("Dates", {"fields": ("last_login", "date_joined", "updated_at")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "phone", "full_name", "role", "password1", "password2")}),)
    filter_horizontal = ["groups", "user_permissions"]


@admin.register(OtpCode)
class OtpCodeAdmin(admin.ModelAdmin):
    list_display = ["phone", "purpose", "attempts", "expires_at", "consumed_at", "created_at"]
    list_filter = ["purpose"]
    search_fields = ["phone"]
    readonly_fields = [f.name for f in OtpCode._meta.fields]


@admin.register(RefreshToken)
class RefreshTokenAdmin(admin.ModelAdmin):
    list_display = ["user", "created_at", "expires_at", "revoked_at"]
    readonly_fields = [f.name for f in RefreshToken._meta.fields]
