"""Managers for appointments and contact leads.

* AppointmentQuerySet gathers the filters every screen needs (upcoming(), for_patient(),
  for_doctor(), on_day(), due_for_reminder() …) so dashboards, the API, the reminder command and
  the slot calculator all use the same definitions.
* AppointmentManager / LeadManager create rows with a unique human-readable reference.
"""
from datetime import timedelta

from django.db import IntegrityError, models, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.core.utils import make_reference


class AppointmentQuerySet(models.QuerySet):
    def active(self):
        return self.exclude(status="CANCELED")

    def scheduled(self):
        return self.filter(starts_at__isnull=False)

    def upcoming(self):
        return self.active().filter(starts_at__gte=timezone.now()).order_by("starts_at")

    def past(self):
        return self.filter(starts_at__lt=timezone.now()).order_by("-starts_at")

    def on_day(self, day):
        return self.filter(starts_at__date=day)

    def for_patient(self, user):
        condition = Q(patient=user)
        if user.phone:
            condition |= Q(patient__isnull=True, phone=user.phone)
        return self.filter(condition)

    def for_doctor(self, doctor):
        return self.filter(doctor=doctor)

    def requests(self):
        """Consultation requests from the website wizard (no doctor/time yet)."""
        return self.filter(starts_at__isnull=True)

    def due_for_reminder(self, hours=24):
        now = timezone.now()
        return self.filter(
            status__in=["PENDING", "CONFIRMED"],
            starts_at__gt=now,
            starts_at__lte=now + timedelta(hours=hours),
            reminder_sent_at__isnull=True,
        )

    def search(self, query):
        if not query:
            return self
        return self.filter(
            Q(reference__icontains=query) | Q(full_name__icontains=query) | Q(phone__icontains=query) | Q(email__icontains=query)
        )

    def status_counts(self):
        return {row["status"]: row["n"] for row in self.order_by().values("status").annotate(n=Count("id"))}


class ReferenceManagerMixin:
    prefix = "NV"

    def create_with_reference(self, **fields):
        """Creates the row with a fresh reference; retries on the (rare) collision."""
        for _ in range(5):
            fields["reference"] = make_reference(self.prefix)
            try:
                with transaction.atomic():
                    return self.create(**fields)
            except IntegrityError as error:
                if "reference" not in str(error):
                    raise
        raise RuntimeError("Could not generate a unique reference")


class AppointmentManager(ReferenceManagerMixin, models.Manager.from_queryset(AppointmentQuerySet)):
    prefix = "NV"


class LeadQuerySet(models.QuerySet):
    def open(self):
        return self.exclude(status="CLOSED")

    def search(self, query):
        if not query:
            return self
        return self.filter(Q(reference__icontains=query) | Q(full_name__icontains=query) | Q(email__icontains=query) | Q(message__icontains=query))


class LeadManager(ReferenceManagerMixin, models.Manager.from_queryset(LeadQuerySet)):
    prefix = "MSG"
