"""Users, one-time SMS codes and refresh tokens."""
import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import Locale
from apps.core.utils import keyed_hash, random_digits, random_token, safe_equal

from .managers import OtpCodeManager, RefreshTokenManager, UserManager


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Administrator"
    EDITOR = "EDITOR", "Content editor"
    DOCTOR = "DOCTOR", "Doctor"
    RECEPTIONIST = "RECEPTIONIST", "Receptionist"
    PATIENT = "PATIENT", "Patient"


class AuthProvider(models.TextChoices):
    PASSWORD = "PASSWORD", "E-mail + password"
    PHONE = "PHONE", "Phone (SMS code)"
    GOOGLE = "GOOGLE", "Google"


STAFF_ROLES = {Role.ADMIN, Role.EDITOR, Role.DOCTOR, Role.RECEPTIONIST}
ADMIN_SITE_ROLES = {Role.ADMIN, Role.EDITOR}


class User(AbstractBaseUser, PermissionsMixin):
    """Patients and clinic staff. Sign-in with e-mail + password, an SMS code, or Google."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, null=True, blank=True)
    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)
    full_name = models.CharField(max_length=120, blank=True)
    avatar_url = models.URLField(blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PATIENT, db_index=True)
    provider = models.CharField(max_length=10, choices=AuthProvider.choices, default=AuthProvider.PASSWORD)
    google_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text="Can open the Django admin site.")
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    date_joined = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users"
        ordering = ["-date_joined"]
        permissions = [("manage_users", "Can change user roles and disable accounts")]
        constraints = [models.CheckConstraint(condition=Q(email__isnull=False) | Q(phone__isnull=False), name="user_has_email_or_phone")]

    def __str__(self):
        return self.display_name

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        self.email = self.email or None
        self.phone = self.phone or None
        self.google_id = self.google_id or None
        # Only admins and editors use the Django admin; other staff use their dashboards.
        self.is_staff = self.is_superuser or self.role in ADMIN_SITE_ROLES
        super().save(*args, **kwargs)

    # --- Convenience -------------------------------------------------------------------
    @property
    def display_name(self):
        return self.full_name or self.email or self.phone or "User"

    @property
    def email_verified(self):
        return self.email_verified_at is not None

    @property
    def phone_verified(self):
        return self.phone_verified_at is not None

    @property
    def is_verified(self):
        return self.email_verified or self.phone_verified

    @property
    def is_patient(self):
        return self.role == Role.PATIENT

    @property
    def is_doctor(self):
        return self.role == Role.DOCTOR

    @property
    def is_clinic_staff(self):
        return self.role in STAFF_ROLES

    def mark_email_verified(self):
        self.email_verified_at = timezone.now()
        self.save(update_fields=["email_verified_at", "updated_at"])

    def mark_phone_verified(self):
        self.phone_verified_at = timezone.now()
        self.save(update_fields=["phone_verified_at", "updated_at"])


class OtpPurpose(models.TextChoices):
    LOGIN = "LOGIN", "Sign in"
    VERIFY_PHONE = "VERIFY_PHONE", "Verify phone number"


class OtpCode(models.Model):
    """A 6-digit SMS code. Only an HMAC of the code is stored; it expires and allows few attempts."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20)
    purpose = models.CharField(max_length=20, choices=OtpPurpose.choices, default=OtpPurpose.LOGIN)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="otp_codes")
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = OtpCodeManager()

    class Meta:
        db_table = "otp_codes"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["phone", "created_at"])]

    def __str__(self):
        return f"{self.phone} ({self.purpose})"

    @staticmethod
    def hash_code(phone, code):
        return keyed_hash(f"{phone}:{code}", "otp")

    @classmethod
    def new_code(cls):
        return random_digits(6)

    @property
    def is_usable(self):
        return self.consumed_at is None and self.expires_at > timezone.now() and self.attempts < settings.OTP["MAX_ATTEMPTS"]

    def check_code(self, code):
        """Counts the attempt and consumes the code when it matches."""
        valid = self.is_usable and safe_equal(self.code_hash, self.hash_code(self.phone, code))
        self.attempts += 1
        if valid:
            self.consumed_at = timezone.now()
        self.save(update_fields=["attempts", "consumed_at"])
        return valid


class RefreshToken(models.Model):
    """Long-lived session for the React frontend. Stored hashed, single-use, rotated on refresh."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="refresh_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = RefreshTokenManager()

    class Meta:
        db_table = "refresh_tokens"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Refresh token for {self.user_id}"

    @staticmethod
    def hash_token(raw):
        return keyed_hash(raw, "refresh")

    @staticmethod
    def new_raw_token():
        return random_token()

    @staticmethod
    def default_expiry():
        return timezone.now() + settings.JWT["REFRESH_TTL"]
