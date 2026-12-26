"""Booking a doctor's slot, appointment details/cancellation, consultation requests and contact."""
import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views import View
from django.views.generic import DetailView, FormView

from apps.clinic.models import Service
from apps.core.mixins import VerifiedUserRequiredMixin
from apps.core.throttle import hit, ip_key
from apps.doctors.forms import ReviewForm
from apps.doctors.models import Doctor
from apps.doctors.scheduling import find_free_slot

from . import services
from .forms import BookingForm, CancelForm, ConsultationRequestForm, ContactForm
from .models import Appointment

logger = logging.getLogger("nuvela.appointments")


class BookAppointmentView(VerifiedUserRequiredMixin, PermissionRequiredMixin, FormView):
    """Patient books the slot picked in the doctor's calendar."""

    permission_required = "appointments.add_appointment"
    template_name = "appointments/book.html"
    form_class = BookingForm

    def dispatch(self, request, *args, **kwargs):
        self.doctor = get_object_or_404(Doctor.objects.bookable().with_translations(request.content_locale), slug=kwargs["slug"])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update(doctor=self.doctor, locale=self.request.content_locale)
        if self.request.method == "GET":
            kwargs["initial"] = {"starts_at": self.request.GET.get("start", "")}
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context["form"]
        raw = form.data.get("starts_at") if form.is_bound else form.initial.get("starts_at")
        slot = None
        if raw:
            parsed = parse_datetime(raw)
            if parsed is not None:
                slot = find_free_slot(self.doctor, parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed))
        context.update(doctor=self.doctor, copy=self.doctor.tr(self.request.content_locale), slot=slot)
        return context

    def get(self, request, *args, **kwargs):
        if not request.GET.get("start"):
            messages.info(request, "Choose a free time in the calendar first.")
            return redirect(self.doctor.get_absolute_url() + "#calendar")
        return super().get(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            appointment = services.book_visit(
                patient=self.request.user,
                doctor=self.doctor,
                starts_at=form.cleaned_data["starts_at"],
                service=form.cleaned_data["service"],
                note=form.cleaned_data["note"],
                contact_channel=form.cleaned_data["contact_channel"],
                locale=self.request.content_locale,
            )
        except services.BookingError as error:
            messages.error(self.request, str(error))
            return redirect(self.doctor.get_absolute_url() + "#calendar")
        messages.success(self.request, f"Your appointment is confirmed. Reference: {appointment.reference}. A confirmation was sent by e-mail/SMS.")
        return redirect(appointment)


class AppointmentDetailView(LoginRequiredMixin, DetailView):
    template_name = "appointments/detail.html"
    context_object_name = "appointment"

    def get_object(self, queryset=None):
        appointment = get_object_or_404(Appointment.objects.select_related("doctor", "service", "patient"), reference=self.kwargs["reference"])
        if not appointment.can_view(self.request.user):
            logger.warning("User %s tried to open appointment %s", self.request.user.pk, appointment.reference)
            raise Http404("Appointment not found")
        return appointment

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        appointment, user = self.object, self.request.user
        context.update(
            can_cancel=appointment.can_cancel(user),
            can_manage=appointment.can_manage(user),
            can_review=appointment.can_review(user),
            cancel_form=CancelForm(),
            review_form=ReviewForm(),
        )
        return context


class CancelAppointmentView(LoginRequiredMixin, View):
    def post(self, request, reference):
        appointment = get_object_or_404(Appointment, reference=reference)
        if not appointment.can_view(request.user):
            raise Http404("Appointment not found")
        form = CancelForm(request.POST)
        reason = form.cleaned_data["reason"] if form.is_valid() else ""
        try:
            services.cancel(appointment, by=request.user, reason=reason)
            messages.success(request, f"Appointment {appointment.reference} was canceled.")
        except services.BookingError as error:
            messages.error(request, str(error))
        return redirect(appointment)


class ConsultationRequestView(FormView):
    """Free consultation request (no doctor/time yet) – staff call the patient back."""

    template_name = "appointments/consultation.html"
    form_class = ConsultationRequestForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["locale"] = self.request.content_locale
        if self.request.method == "GET":
            user = self.request.user
            initial = {"full_name": user.full_name, "phone": user.phone, "email": user.email} if user.is_authenticated else {}
            service = Service.objects.active().filter(slug=self.request.GET.get("service", "")).first()
            if service:
                initial["service"] = service
            kwargs["initial"] = initial
        return kwargs

    def form_valid(self, form):
        if not hit(ip_key(self.request, "request"), limit=10, window_seconds=3600):
            messages.error(self.request, "Too many requests from this network. Please try again later.")
            return self.form_invalid(form)
        data = {k: v for k, v in form.cleaned_data.items() if k != "accept"}
        data.update(source="portal-form", locale=self.request.content_locale)
        user = self.request.user if self.request.user.is_authenticated else None
        appointment = services.create_request(data=data, user=user)
        return render(self.request, "appointments/request_sent.html", {"appointment": appointment})


class ContactView(FormView):
    template_name = "appointments/contact.html"
    form_class = ContactForm

    def form_valid(self, form):
        if not hit(ip_key(self.request, "contact"), limit=10, window_seconds=3600):
            messages.error(self.request, "Too many messages from this network. Please try again later.")
            return self.form_invalid(form)
        lead = services.create_lead(**form.cleaned_data, locale=self.request.content_locale)
        messages.success(self.request, f"Thank you! Your message was received. Reference: {lead.reference}.")
        return redirect("appointments:contact")
