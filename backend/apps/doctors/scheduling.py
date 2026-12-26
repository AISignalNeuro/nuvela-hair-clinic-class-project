"""Free-slot calculation: working hours − days off − booked appointments − past times."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.conf import settings
from django.utils import timezone


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime

    @property
    def label(self):
        return timezone.localtime(self.start).strftime("%H:%M")

    def as_dict(self):
        return {"start": self.start.isoformat(), "end": self.end.isoformat(), "label": self.label}


def booking_window():
    today = timezone.localdate()
    return today, today + timedelta(days=settings.BOOKING["MAX_DAYS_AHEAD"])


def all_slots(doctor, day):
    """Every slot in the doctor's working hours on `day` (aware datetimes, clinic time zone)."""
    tz = timezone.get_current_timezone()
    slots = []
    for block in doctor.working_hours.for_date(day):
        cursor = datetime.combine(day, block.start_time, tzinfo=tz)
        end_of_block = datetime.combine(day, block.end_time, tzinfo=tz)
        step = timedelta(minutes=block.slot_minutes)
        while cursor + step <= end_of_block:
            slots.append(Slot(cursor, cursor + step))
            cursor += step
    return slots


def free_slots(doctor, day, *, exclude_appointment=None):
    """Slots on `day` that can still be booked."""
    first_day, last_day = booking_window()
    if not isinstance(day, date) or day < first_day or day > last_day:
        return []
    if not doctor.accepts_appointments or doctor.days_off.filter(date=day).exists():
        return []
    taken = doctor.appointments.active().on_day(day)
    if exclude_appointment is not None:
        taken = taken.exclude(pk=exclude_appointment.pk)
    taken_ranges = list(taken.values_list("starts_at", "ends_at"))
    earliest = timezone.now() + timedelta(minutes=settings.BOOKING["MIN_LEAD_MINUTES"])
    result = []
    for slot in all_slots(doctor, day):
        if slot.start < earliest:
            continue
        if any(start < slot.end and (end or start) > slot.start for start, end in taken_ranges):
            continue
        result.append(slot)
    return result


def find_free_slot(doctor, starts_at):
    """The free slot that starts exactly at `starts_at`, or None."""
    local = timezone.localtime(starts_at)
    return next((s for s in free_slots(doctor, local.date()) if s.start == starts_at), None)


def calendar_days(doctor, days=14):
    """Next `days` days with the number of free slots (used by the calendar strip)."""
    start, _ = booking_window()
    return [{"date": start + timedelta(days=i), "free": len(free_slots(doctor, start + timedelta(days=i)))} for i in range(days)]
