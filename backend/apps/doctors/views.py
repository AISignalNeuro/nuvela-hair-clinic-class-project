"""Doctor search, profile with calendar of free slots (AJAX), and patient reviews."""
import logging
from datetime import date

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, ListView

from apps.appointments.models import Appointment
from apps.core.models import SiteSetting
from apps.core.utils import paginate

from .forms import DoctorSearchForm, ReviewForm
from .models import Doctor, Specialty
from .scheduling import booking_window, calendar_days, free_slots

logger = logging.getLogger("nuvela.doctors")
RECENT_KEY = "recent_doctors"
SEARCH_KEY = "doctor_search"


def remember_doctor(session, slug, limit=4):
    """Keeps the last viewed doctors in the session (most recent first)."""
    recent = [s for s in session.get(RECENT_KEY, []) if s != slug]
    session[RECENT_KEY] = [slug, *recent][:limit]


def recent_doctors(request, exclude=None):
    slugs = [s for s in request.session.get(RECENT_KEY, []) if s != exclude]
    found = {d.slug: d for d in Doctor.objects.active().filter(slug__in=slugs).with_translations(request.content_locale)}
    return [found[s] for s in slugs if s in found]


class DoctorListView(ListView):
    template_name = "doctors/doctor_list.html"
    context_object_name = "doctors"
    paginate_by = 6

    def get_queryset(self):
        params = self.request.GET if self.request.GET else self.request.session.get(SEARCH_KEY, {})
        self.form = DoctorSearchForm(params or None)
        query, specialty = "", ""
        if self.form.is_valid():
            query = self.form.cleaned_data["q"]
            specialty = self.form.cleaned_data["specialty"].slug if self.form.cleaned_data["specialty"] else ""
        if self.request.GET:
            # Remember the last search in the session so "Doctors" reopens it.
            self.request.session[SEARCH_KEY] = {"q": query, "specialty": specialty}
        logger.info("Doctor search q=%r specialty=%r", query, specialty)
        return (
            Doctor.objects.active()
            .search(query, specialty)
            .with_rating()
            .prefetch_related("specialties")
            .with_translations(self.request.content_locale)
            .order_by("-accepts_appointments", "sort_order")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(form=self.form, specialties=Specialty.objects.all(), recent=recent_doctors(self.request))
        return context


class DoctorDetailView(DetailView):
    template_name = "doctors/doctor_detail.html"
    context_object_name = "doctor"

    def get_object(self, queryset=None):
        locale = self.request.content_locale
        doctor = (
            Doctor.objects.active()
            .with_rating()
            .with_translations(locale)
            .prefetch_related("specialties", "services__translations", "working_hours")
            .filter(slug=self.kwargs["slug"])
            .first()
        )
        if doctor is None:
            raise Http404("Doctor not found")
        return doctor

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        doctor, locale = self.object, self.request.content_locale
        remember_doctor(self.request.session, doctor.slug)
        reviews = doctor.reviews.published().select_related("patient")
        lat, lng = doctor.map_point(SiteSetting.objects.current().data)
        context.update(
            copy=doctor.tr(locale),
            reviews_page=paginate(self.request, reviews, per_page=4, param="reviews"),
            rating_summary=reviews.summary(),
            days=calendar_days(doctor, 14) if doctor.accepts_appointments else [],
            working_hours=doctor.working_hours.active(),
            map_lat=lat,
            map_lng=lng,
            recent=recent_doctors(self.request, exclude=doctor.slug),
        )
        logger.info("Doctor profile viewed slug=%s", doctor.slug)
        return context


class DoctorSlotsView(View):
    """AJAX endpoint for the calendar: GET ?date=YYYY-MM-DD → free slots as JSON."""

    def get(self, request, slug):
        doctor = get_object_or_404(Doctor.objects.active(), slug=slug)
        try:
            day = date.fromisoformat(request.GET.get("date", ""))
        except ValueError:
            return JsonResponse({"error": "Use ?date=YYYY-MM-DD"}, status=400)
        first, last = booking_window()
        slots = free_slots(doctor, day)
        return JsonResponse(
            {
                "doctor": doctor.slug,
                "date": day.isoformat(),
                "bookable": first <= day <= last,
                "slots": [s.as_dict() for s in slots],
            }
        )


class ReviewCreateView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """A patient rates the doctor after a completed appointment (one review per appointment)."""

    permission_required = "doctors.add_review"

    def post(self, request, reference):
        appointment = get_object_or_404(Appointment.objects.select_related("doctor"), reference=reference)
        if not appointment.can_review(request.user):
            messages.error(request, "You can review a doctor once, after a completed appointment.")
            return redirect(appointment)
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.doctor, review.patient, review.appointment = appointment.doctor, request.user, appointment
            review.save()
            logger.info("Review %s★ for doctor=%s by user=%s", review.rating, appointment.doctor.slug, request.user.pk)
            messages.success(request, "Thank you for your review!")
            return redirect(appointment.doctor)
        messages.error(request, "Please choose a rating between 1 and 5.")
        return redirect(appointment)
