"""Consultation requests, booking a doctor's slot, the patient's own appointments, contact form."""
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.appointments import services
from apps.appointments.models import Appointment
from apps.clinic.models import Service
from apps.core.throttle import hit, ip_key
from apps.core.utils import normalize_phone
from apps.doctors.models import Doctor

from .. import forms as f
from ..http import ApiError, api_view, created, json_body, ok
from ..serializers import appointment_view

CHANNELS = {"whatsapp": "WHATSAPP", "phone": "PHONE", "email": "EMAIL"}


def _limit(request, scope):
    if not hit(ip_key(request, f"api-{scope}"), 20, 600):
        raise ApiError(429, "Too many requests. Please wait a few minutes.")


@api_view(methods=("POST",), auth="optional")
def create_appointment(request):
    _limit(request, "appointments")
    form = f.AppointmentApiForm(f.snake_case(json_body(request)))
    if not form.is_valid():
        raise ApiError.from_form(form)
    data = form.cleaned_data
    phone = normalize_phone(data["phone"])
    if not phone:
        raise ApiError(400, "Please enter a valid phone number")
    service = None
    if data["service_slug"]:
        service = Service.objects.filter(slug=data["service_slug"]).first()
        if service is None:
            raise ApiError(400, "Unknown treatment")
    user = request.api_user

    if data["doctor_slug"]:
        # Book a free slot of a doctor (patients must be signed in and verified).
        if user is None:
            raise ApiError(401, "Please sign in to book a doctor's time slot")
        if not user.is_verified:
            raise ApiError(403, "Please verify your e-mail address or phone number first")
        doctor = Doctor.objects.bookable().filter(slug=data["doctor_slug"]).first()
        if doctor is None:
            raise ApiError(400, "Unknown doctor")
        starts_at = data["starts_at"] if timezone.is_aware(data["starts_at"]) else timezone.make_aware(data["starts_at"])
        try:
            appointment = services.book_visit(
                patient=user,
                doctor=doctor,
                starts_at=starts_at,
                service=service,
                note=data["note"],
                contact_channel=CHANNELS[data["contact_channel"] or "whatsapp"],
                locale=data["locale"] or "en",
                source=data["source"] or "api",
            )
        except services.BookingError as error:
            raise ApiError(409, str(error)) from error
    else:
        fields = {
            "full_name": data["full_name"],
            "phone": phone,
            "email": (data["email"] or "").lower(),
            "country": (data["country"] or "").upper(),
            "service": service,
            "contact_channel": CHANNELS[data["contact_channel"] or "whatsapp"],
            "preferred_date": data["preferred_date"],
            "companions": data["companions"],
            "airport": data["airport"] or "",
            "concern": data["concern"],
            "hair_loss_duration": data["hair_loss_duration"],
            "previous_transplant": data["previous_transplant"],
            "note": data["note"],
            "source": data["source"] or "website",
            "locale": data["locale"] or "en",
        }
        appointment = services.create_request(data=fields, user=user)
    return created({"id": str(appointment.pk), "reference": appointment.reference, "status": appointment.status, "createdAt": appointment.created_at.isoformat()})


@api_view(auth="required")
def my_appointments(request):
    items = Appointment.objects.for_patient(request.api_user).select_related("service", "doctor").order_by("-created_at")
    return ok([appointment_view(a) for a in items])


@api_view(methods=("POST",), auth="required")
def cancel_appointment(request, reference):
    appointment = get_object_or_404(Appointment.objects.select_related("doctor"), reference=reference)
    if not appointment.can_view(request.api_user):
        raise ApiError(404, "Resource not found")
    form = f.CancelApiForm(f.snake_case(json_body(request)))
    reason = form.cleaned_data["reason"] if form.is_valid() else ""
    try:
        services.cancel(appointment, by=request.api_user, reason=reason)
    except services.BookingError as error:
        raise ApiError(409, str(error)) from error
    return ok(appointment_view(appointment))


@api_view(methods=("POST",))
def contact(request):
    _limit(request, "contact")
    form = f.LeadApiForm(f.snake_case(json_body(request)))
    if not form.is_valid():
        raise ApiError.from_form(form)
    data = form.cleaned_data
    phone = normalize_phone(data["phone"]) if data["phone"] else ""
    if data["phone"] and not phone:
        raise ApiError(400, "Please enter a valid phone number")
    lead = services.create_lead(
        full_name=data["full_name"],
        email=data["email"].lower(),
        phone=phone,
        subject=data["subject"] or "other",
        message=data["message"],
        locale=data["locale"] or "en",
    )
    return created({"id": str(lead.pk), "reference": lead.reference, "createdAt": lead.created_at.isoformat()})
