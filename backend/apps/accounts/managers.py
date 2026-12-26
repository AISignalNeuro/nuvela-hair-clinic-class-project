"""Custom managers and querysets for accounts.

* UserManager: creates users by e-mail or phone and adds role filters (patients(), doctors() …)
  so views never repeat `filter(role=...)`.
* OtpCodeManager: issues codes with per-phone throttling and finds the latest usable code.
* RefreshTokenManager: issues, rotates and revokes hashed refresh tokens.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.db import models
from django.db.models import Q
from django.utils import timezone


class UserQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def patients(self):
        return self.filter(role="PATIENT")

    def doctors(self):
        return self.filter(role="DOCTOR")

    def clinic_staff(self):
        return self.exclude(role="PATIENT")

    def verified(self):
        return self.filter(Q(email_verified_at__isnull=False) | Q(phone_verified_at__isnull=False))

    def search(self, query):
        if not query:
            return self
        return self.filter(Q(full_name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query))


class UserManager(BaseUserManager.from_queryset(UserQuerySet)):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        email = self.normalize_email(email).lower() if email else None
        user = self.model(email=email, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email=None, password=None, **extra):
        extra.setdefault("role", "PATIENT")
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password, **extra):
        extra.update(role="ADMIN", is_superuser=True, email_verified_at=timezone.now())
        return self._create_user(email, password, **extra)

    def get_or_create_for_phone(self, phone):
        """Phone sign-in: finds the user by number or creates a patient account for it."""
        user = self.filter(phone=phone).first()
        if user:
            return user, False
        return self.create_user(phone=phone, provider="PHONE", phone_verified_at=timezone.now()), True


class OtpCodeQuerySet(models.QuerySet):
    def for_phone(self, phone, purpose):
        return self.filter(phone=phone, purpose=purpose)

    def recent(self, minutes):
        return self.filter(created_at__gt=timezone.now() - timedelta(minutes=minutes))

    def usable(self):
        return self.filter(consumed_at__isnull=True, expires_at__gt=timezone.now(), attempts__lt=settings.OTP["MAX_ATTEMPTS"])


class OtpThrottled(Exception):
    pass


class OtpCodeManager(models.Manager.from_queryset(OtpCodeQuerySet)):
    def issue(self, phone, purpose, user=None):
        """Creates a code and returns (otp, plain_code). Raises OtpThrottled after 3 codes in 10 minutes."""
        cfg = settings.OTP
        if self.filter(phone=phone).recent(cfg["WINDOW_MINUTES"]).count() >= cfg["MAX_PER_WINDOW"]:
            raise OtpThrottled
        code = self.model.new_code()
        otp = self.create(
            phone=phone,
            purpose=purpose,
            user=user,
            code_hash=self.model.hash_code(phone, code),
            expires_at=timezone.now() + timedelta(minutes=cfg["TTL_MINUTES"]),
        )
        return otp, code

    def latest_usable(self, phone, purpose):
        return self.for_phone(phone, purpose).usable().order_by("-created_at").first()


class RefreshTokenQuerySet(models.QuerySet):
    def active(self):
        return self.filter(revoked_at__isnull=True, expires_at__gt=timezone.now())


class RefreshTokenManager(models.Manager.from_queryset(RefreshTokenQuerySet)):
    def issue(self, user):
        raw = self.model.new_raw_token()
        self.create(user=user, token_hash=self.model.hash_token(raw), expires_at=self.model.default_expiry())
        return raw

    def rotate(self, raw):
        """Revokes a valid token and returns (user, new_raw_token), or (None, None)."""
        token = self.active().select_related("user").filter(token_hash=self.model.hash_token(raw)).first()
        if token is None or not token.user.is_active:
            return None, None
        token.revoked_at = timezone.now()
        token.save(update_fields=["revoked_at"])
        return token.user, self.issue(token.user)

    def revoke(self, raw):
        return self.active().filter(token_hash=self.model.hash_token(raw)).update(revoked_at=timezone.now())

    def revoke_all(self, user):
        return self.active().filter(user=user).update(revoked_at=timezone.now())
