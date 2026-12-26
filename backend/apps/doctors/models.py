"""Doctors, their specialties, weekly working hours, days off and patient reviews."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse

from apps.core.models import TimeStampedModel, TranslatableMixin, TranslationBase

from .managers import DoctorQuerySet, ReviewQuerySet, WorkingHourQuerySet


class Specialty(models.Model):
    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=255, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "specialties"
        ordering = ["sort_order", "name"]
        verbose_name_plural = "specialties"

    def __str__(self):
        return self.name


class Doctor(TranslatableMixin, TimeStampedModel):
    """A clinic doctor (or patient-care specialist). Linked to a User account to sign in."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="doctor_profile")
    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    initials = models.CharField(max_length=4)
    title = models.CharField(max_length=20, blank=True, help_text='e.g. "Dr."')
    years_experience = models.PositiveSmallIntegerField(default=0)
    languages = models.JSONField(default=list)
    hue = models.PositiveSmallIntegerField(default=180, help_text="Avatar colour (0-360).")
    specialties = models.ManyToManyField(Specialty, blank=True, related_name="doctors")
    services = models.ManyToManyField("clinic.Service", blank=True, related_name="doctors", help_text="Treatments this doctor performs.")
    consultation_fee = models.PositiveIntegerField(default=0, help_text="EUR, 0 = free consultation.")
    office_address = models.CharField(max_length=255, blank=True, help_text="Leave empty to use the clinic address.")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accepts_appointments = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    objects = DoctorQuerySet.as_manager()

    class Meta:
        db_table = "doctors"
        ordering = ["sort_order", "name"]
        permissions = [("manage_own_schedule", "Can edit own profile, working hours and days off")]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("doctors:detail", args=[self.slug])

    def map_point(self, site_data):
        """Office coordinates, or the clinic's location from the site settings."""
        if self.latitude is not None and self.longitude is not None:
            return float(self.latitude), float(self.longitude)
        geo = site_data.get("geo") or {}
        return geo.get("lat"), geo.get("lng")


class DoctorTranslation(TranslationBase):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="translations")
    role = models.CharField(max_length=120)
    bio = models.TextField()
    specialties = models.JSONField(default=list, help_text="Short focus areas shown on the profile.")

    class Meta:
        db_table = "doctor_translations"
        constraints = [models.UniqueConstraint(fields=["doctor", "locale"], name="uniq_doctor_locale")]


class Weekday(models.IntegerChoices):
    MONDAY = 0, "Monday"
    TUESDAY = 1, "Tuesday"
    WEDNESDAY = 2, "Wednesday"
    THURSDAY = 3, "Thursday"
    FRIDAY = 4, "Friday"
    SATURDAY = 5, "Saturday"
    SUNDAY = 6, "Sunday"


class WorkingHour(models.Model):
    """A weekly block when the doctor sees patients, split into slots of `slot_minutes`."""

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="working_hours")
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(10), MaxValueValidator(240)])
    is_active = models.BooleanField(default=True)

    objects = WorkingHourQuerySet.as_manager()

    class Meta:
        db_table = "working_hours"
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(condition=Q(end_time__gt=models.F("start_time")), name="working_hour_end_after_start"),
            models.UniqueConstraint(fields=["doctor", "weekday", "start_time"], name="uniq_working_hour_start"),
        ]

    def __str__(self):
        return f"{self.get_weekday_display()} {self.start_time:%H:%M}-{self.end_time:%H:%M}"


class DayOff(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="days_off")
    date = models.DateField()
    reason = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = "doctor_days_off"
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["doctor", "date"], name="uniq_doctor_day_off")]
        verbose_name_plural = "days off"

    def __str__(self):
        return f"{self.doctor} off on {self.date}"


class Review(models.Model):
    """Rating (1-5) and comment, allowed once per completed appointment."""

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="reviews")
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    appointment = models.OneToOneField("appointments.Appointment", null=True, blank=True, on_delete=models.SET_NULL, related_name="review")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=1500, blank=True)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        db_table = "reviews"
        ordering = ["-created_at"]
        permissions = [("moderate_reviews", "Can publish or hide reviews")]
        constraints = [models.CheckConstraint(condition=Q(rating__gte=1) & Q(rating__lte=5), name="review_rating_1_5")]

    def __str__(self):
        return f"{self.rating}★ for {self.doctor}"
