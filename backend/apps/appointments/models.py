"""Appointments (doctor visits and website consultation requests) and contact messages."""
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Locale, TimeStampedModel

from .managers import AppointmentManager, LeadManager


class AppointmentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    CONFIRMED = "CONFIRMED", "Confirmed"
    COMPLETED = "COMPLETED", "Completed"
    CANCELED = "CANCELED", "Canceled"


class ContactChannel(models.TextChoices):
    WHATSAPP = "WHATSAPP", "WhatsApp"
    PHONE = "PHONE", "Phone call"
    EMAIL = "EMAIL", "E-mail"


ALLOWED_TRANSITIONS = {
    AppointmentStatus.PENDING: {AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELED},
    AppointmentStatus.CONFIRMED: {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELED},
    AppointmentStatus.COMPLETED: set(),
    AppointmentStatus.CANCELED: set(),
}


class Appointment(TimeStampedModel):
    """A visit booked in a doctor's free slot, or a consultation request sent from the website."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=16, unique=True, editable=False)
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    doctor = models.ForeignKey("doctors.Doctor", null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    service = models.ForeignKey("clinic.Service", null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=AppointmentStatus.choices, default=AppointmentStatus.PENDING)

    # Contact details are copied at booking time so the record stays complete.
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    country = models.CharField(max_length=2, blank=True)
    contact_channel = models.CharField(max_length=10, choices=ContactChannel.choices, default=ContactChannel.WHATSAPP)

    # Website consultation wizard
    preferred_date = models.DateField(null=True, blank=True)
    companions = models.PositiveSmallIntegerField(null=True, blank=True)
    airport = models.CharField(max_length=10, blank=True)
    concern = models.CharField(max_length=40, blank=True)
    hair_loss_duration = models.CharField(max_length=20, blank=True)
    previous_transplant = models.BooleanField(null=True, blank=True)

    note = models.TextField(blank=True)
    source = models.CharField(max_length=40, blank=True)
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)
    staff_note = models.TextField(blank=True, help_text="Visible to clinic staff and the doctor only.")
    cancel_reason = models.CharField(max_length=255, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    confirmation_sent_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    objects = AppointmentManager()

    class Meta:
        db_table = "appointments"
        ordering = ["-created_at"]
        permissions = [
            ("manage_appointments", "Can view and manage every appointment"),
            ("view_patient_info", "Can view patient contact details and history"),
            ("view_clinic_stats", "Can view clinic statistics"),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["doctor", "starts_at"]),
            models.Index(fields=["phone"]),
        ]
        constraints = [
            # A doctor cannot have two active appointments starting at the same time.
            models.UniqueConstraint(
                fields=["doctor", "starts_at"],
                condition=Q(starts_at__isnull=False) & ~Q(status="CANCELED"),
                name="uniq_active_doctor_slot",
            ),
            models.CheckConstraint(condition=Q(ends_at__isnull=True) | Q(ends_at__gt=models.F("starts_at")), name="appointment_ends_after_start"),
        ]

    def __str__(self):
        return self.reference

    def get_absolute_url(self):
        return reverse("appointments:detail", args=[self.reference])

    # --- State --------------------------------------------------------------------------
    @property
    def is_visit(self):
        return self.starts_at is not None

    @property
    def is_open(self):
        return self.status in {AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED}

    @property
    def is_upcoming(self):
        return self.is_open and self.starts_at is not None and self.starts_at > timezone.now()

    def allowed_next_statuses(self):
        return sorted(ALLOWED_TRANSITIONS.get(self.status, set()))

    def can_transition_to(self, status):
        return status in ALLOWED_TRANSITIONS.get(self.status, set())

    # --- Object-level permissions --------------------------------------------------------
    def is_owned_by(self, user):
        return user.is_authenticated and (self.patient_id == user.pk or (self.patient_id is None and user.phone and self.phone == user.phone))

    def is_doctor(self, user):
        return user.is_authenticated and self.doctor is not None and self.doctor.user_id == user.pk

    def can_view(self, user):
        return self.is_owned_by(user) or self.is_doctor(user) or user.has_perm("appointments.manage_appointments")

    def can_manage(self, user):
        """Confirm / complete / cancel as clinic staff or as the appointment's doctor."""
        return self.is_doctor(user) or user.has_perm("appointments.manage_appointments")

    def can_cancel(self, user):
        if not self.is_open:
            return False
        if self.can_manage(user):
            return True
        if not self.is_owned_by(user):
            return False
        if self.starts_at is None:
            return True
        return self.starts_at - timezone.now() >= timedelta(hours=settings.BOOKING["CANCEL_UNTIL_HOURS"])

    def can_review(self, user):
        return (
            self.status == AppointmentStatus.COMPLETED
            and self.doctor_id is not None
            and self.patient_id == getattr(user, "pk", None)
            and not hasattr(self, "review")
        )


class LeadStatus(models.TextChoices):
    NEW = "NEW", "New"
    CONTACTED = "CONTACTED", "Contacted"
    CLOSED = "CLOSED", "Closed"


class LeadSubject(models.TextChoices):
    CONSULTATION = "consultation", "Consultation"
    PRICING = "pricing", "Prices & packages"
    TRAVEL = "travel", "Travel & accommodation"
    OTHER = "other", "Other"


class Lead(TimeStampedModel):
    """A message sent with the contact form."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=16, unique=True, editable=False)
    full_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=20, choices=LeadSubject.choices, default=LeadSubject.OTHER)
    message = models.TextField()
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)
    status = models.CharField(max_length=10, choices=LeadStatus.choices, default=LeadStatus.NEW)
    staff_note = models.TextField(blank=True)

    objects = LeadManager()

    class Meta:
        db_table = "leads"
        ordering = ["-created_at"]
        permissions = [("handle_leads", "Can read and answer contact messages")]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.reference} · {self.full_name}"
