"""Test helpers shared by every app's tests (small factories, no external library)."""
from datetime import datetime, time, timedelta
from itertools import count

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone

from apps.clinic.models import Service
from apps.core.sms import MemorySmsBackend
from apps.doctors.models import Doctor, Specialty, WorkingHour

_seq = count(1)
PASSWORD = "Str0ng-pass-123"

test_settings = override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SMS_BACKEND="apps.core.sms.MemorySmsBackend",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests"}},
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)


def make_user(role="PATIENT", verified=True, **extra):
    n = next(_seq)
    data = {"email": f"user{n}@example.com", "full_name": f"Test User {n}", "phone": f"+90532{n:07d}", "role": role}
    data.update(extra)
    if verified:
        data.setdefault("email_verified_at", timezone.now())
    return get_user_model().objects.create_user(password=PASSWORD, **data)


def make_service(slug=None, **extra):
    n = next(_seq)
    service = Service.objects.create(slug=slug or f"service-{n}", category="hair", icon="gem", art="scalp", price_from=1000, **extra)
    service.translations.create(
        locale="en", title=f"Service {n}", short_title=f"S{n}", tagline="Tagline", summary="Summary", intro="Intro", meta_title="M", meta_description="D"
    )
    service.translations.create(
        locale="tr", title=f"Hizmet {n}", short_title=f"H{n}", tagline="Slogan", summary="Özet", intro="Giriş", meta_title="M", meta_description="D"
    )
    return service


def make_doctor(name="Dr. Test Doctor", with_user=True, all_week=True, slot_minutes=30, **extra):
    n = next(_seq)
    doctor = Doctor.objects.create(slug=f"doctor-{n}", name=name, initials="TD", years_experience=10, languages=["en"], **extra)
    doctor.translations.create(locale="en", role="Hair surgeon", bio="Bio", specialties=["FUE"])
    specialty, _ = Specialty.objects.get_or_create(slug="hair-transplant", defaults={"name": "Hair transplant surgery"})
    doctor.specialties.add(specialty)
    if with_user:
        doctor.user = make_user("DOCTOR", full_name=name)
        doctor.save()
    if all_week:
        for weekday in range(7):
            WorkingHour.objects.create(doctor=doctor, weekday=weekday, start_time=time(9, 0), end_time=time(17, 0), slot_minutes=slot_minutes)
    return doctor


def at(days, hour=10, minute=0):
    """Aware datetime `days` from today at hour:minute (clinic time zone)."""
    day = timezone.localdate() + timedelta(days=days)
    return datetime.combine(day, time(hour, minute), tzinfo=timezone.get_current_timezone())


def clear_sms():
    MemorySmsBackend.outbox.clear()
    return MemorySmsBackend.outbox
