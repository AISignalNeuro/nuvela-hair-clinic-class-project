"""A dedicated dashboard for every user type: patient, doctor, receptionist/admin, editor.

Access uses Django permissions (assigned per role in apps/accounts/roles.py) plus object-level
checks on the appointment (its patient or its doctor). Status changes work as normal form posts
and as fetch()/AJAX calls that return JSON.
"""
import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.accounts.models import Role
from apps.appointments import services
from apps.appointments.forms import StatusForm
from apps.appointments.models import Appointment, AppointmentStatus, Lead, LeadStatus
from apps.clinic.models import GalleryCase, Service
from apps.core.mixins import RoleRequiredMixin, StaffPermissionMixin
from apps.core.utils import paginate
from apps.doctors.forms import DayOffForm, DoctorProfileForm, WorkingHourFormSet
from apps.doctors.models import Doctor, Review
from apps.journal.models import BlogPost, Faq

from .forms import AppointmentFilterForm, UserAccessForm

logger = logging.getLogger("nuvela.dashboard")
User = get_user_model()


def wants_json(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")


class DashboardHomeView(LoginRequiredMixin, View):
    """Sends each user to the dashboard of their role."""

    def get(self, request):
        role = request.user.role
        target = {
            Role.PATIENT: "dashboard:patient",
            Role.DOCTOR: "dashboard:doctor",
            Role.RECEPTIONIST: "dashboard:staff",
            Role.ADMIN: "dashboard:staff",
            Role.EDITOR: "dashboard:editor",
        }.get(role, "dashboard:patient")
        return redirect(target)


# --- Patient -------------------------------------------------------------------------------
class PatientDashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = (Role.PATIENT,)
    template_name = "dashboard/patient.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        mine = Appointment.objects.for_patient(user).select_related("doctor", "service")
        context.update(
            upcoming=mine.upcoming(),
            history=paginate(self.request, mine.filter(Q(starts_at__lt=timezone.now()) | Q(status="CANCELED")).order_by("-starts_at", "-created_at"), per_page=5),
            requests=mine.requests().order_by("-created_at")[:5],
            to_review=mine.filter(status=AppointmentStatus.COMPLETED, review__isnull=True, doctor__isnull=False),
            my_reviews=user.reviews.select_related("doctor")[:5],
        )
        return context


# --- Doctor --------------------------------------------------------------------------------
class DoctorAreaMixin(RoleRequiredMixin):
    allowed_roles = (Role.DOCTOR,)

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role == Role.DOCTOR:
            self.doctor = Doctor.objects.filter(user=request.user).first()
            if self.doctor is None:
                messages.error(request, "Your account is not linked to a doctor profile yet. Please contact the clinic admin.")
                return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)


class DoctorDashboardView(DoctorAreaMixin, TemplateView):
    template_name = "dashboard/doctor.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        doctor = self.doctor
        today = timezone.localdate()
        visits = Appointment.objects.for_doctor(doctor).select_related("patient", "service")
        week_end = today + timedelta(days=7)
        context.update(
            doctor=doctor,
            today_visits=visits.active().on_day(today).order_by("starts_at"),
            upcoming=paginate(self.request, visits.upcoming().filter(starts_at__date__gt=today), per_page=8),
            week_count=visits.active().filter(starts_at__date__gte=today, starts_at__date__lt=week_end).count(),
            completed_count=visits.filter(status=AppointmentStatus.COMPLETED).count(),
            rating=doctor.reviews.published().summary(),
            latest_reviews=doctor.reviews.published().select_related("patient")[:3],
            has_hours=doctor.working_hours.active().exists(),
        )
        return context


class DoctorScheduleView(DoctorAreaMixin, View):
    """Weekly working hours (formset) and days off."""

    template_name = "dashboard/doctor_schedule.html"

    def render_page(self, formset=None, day_off_form=None):
        return render(
            self.request,
            self.template_name,
            {
                "doctor": self.doctor,
                "formset": formset or WorkingHourFormSet(instance=self.doctor),
                "day_off_form": day_off_form or DayOffForm(doctor=self.doctor),
                "days_off": self.doctor.days_off.filter(date__gte=timezone.localdate()),
            },
        )

    def get(self, request):
        return self.render_page()

    def post(self, request):
        action = request.POST.get("action")
        if action == "hours":
            formset = WorkingHourFormSet(request.POST, instance=self.doctor)
            if formset.is_valid():
                formset.save()
                logger.info("Working hours updated doctor=%s", self.doctor.slug)
                messages.success(request, "Your working hours were saved.")
                return redirect("dashboard:doctor_schedule")
            return self.render_page(formset=formset)
        if action == "day_off":
            form = DayOffForm(request.POST, doctor=self.doctor)
            if form.is_valid():
                day_off = form.save(commit=False)
                day_off.doctor = self.doctor
                day_off.save()
                logger.info("Day off added doctor=%s date=%s", self.doctor.slug, day_off.date)
                messages.success(request, f"{day_off.date:%d %b %Y} is marked as a day off.")
                return redirect("dashboard:doctor_schedule")
            return self.render_page(day_off_form=form)
        if action == "remove_day_off":
            self.doctor.days_off.filter(pk=request.POST.get("day_off")).delete()
            messages.success(request, "Day off removed.")
        return redirect("dashboard:doctor_schedule")


class DoctorProfileEditView(DoctorAreaMixin, View):
    template_name = "dashboard/doctor_profile.html"

    def get(self, request):
        return render(request, self.template_name, {"form": DoctorProfileForm(instance=self.doctor), "doctor": self.doctor})

    def post(self, request):
        form = DoctorProfileForm(request.POST, instance=self.doctor)
        if form.is_valid():
            form.save()
            logger.info("Doctor profile updated doctor=%s", self.doctor.slug)
            messages.success(request, "Your public profile was updated.")
            return redirect("dashboard:doctor_profile")
        return render(request, self.template_name, {"form": form, "doctor": self.doctor})


class PatientInfoView(LoginRequiredMixin, View):
    """Patient details and visit history: clinic staff, or a doctor who has seen/will see the patient."""

    def get(self, request, user_id):
        if not request.user.has_perm("appointments.view_patient_info"):
            raise Http404("Not found")
        patient = get_object_or_404(User.objects.patients(), pk=user_id)
        visits = Appointment.objects.for_patient(patient).select_related("doctor", "service").order_by("-starts_at", "-created_at")
        if request.user.role == Role.DOCTOR:
            doctor = Doctor.objects.filter(user=request.user).first()
            visits = visits.filter(doctor=doctor)
            if doctor is None or not visits.exists():
                raise Http404("Not found")
        logger.info("Patient info viewed patient=%s by=%s", patient.pk, request.user.pk)
        return render(request, "dashboard/patient_info.html", {"patient": patient, "visits": visits})


# --- Receptionist / admin ----------------------------------------------------------------------
class StaffDashboardView(StaffPermissionMixin, TemplateView):
    permission_required = "appointments.view_clinic_stats"
    template_name = "dashboard/staff.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        form = AppointmentFilterForm(self.request.GET or None)
        appointments = Appointment.objects.select_related("doctor", "service", "patient").order_by("-created_at")
        if form.is_valid():
            data = form.cleaned_data
            appointments = appointments.search(data["q"])
            if data["status"]:
                appointments = appointments.filter(status=data["status"])
            if data["doctor"]:
                appointments = appointments.filter(doctor=data["doctor"])
            if data["day"]:
                appointments = appointments.on_day(data["day"])
            if data["kind"] == "visits":
                appointments = appointments.scheduled()
            elif data["kind"] == "requests":
                appointments = appointments.requests()
        query = self.request.GET.copy()
        query.pop("page", None)
        counts = Appointment.objects.status_counts()
        context.update(
            form=form,
            page_obj=paginate(self.request, appointments, per_page=10),
            querystring=query.urlencode(),
            counts=counts,
            total=sum(counts.values()),
            today_count=Appointment.objects.active().on_day(today).count(),
            new_leads=Lead.objects.filter(status=LeadStatus.NEW).count(),
            patients=User.objects.patients().count(),
            per_doctor=Doctor.objects.bookable().annotate(n=Count("appointments", filter=Q(appointments__starts_at__date__gte=today) & ~Q(appointments__status="CANCELED"))),
            can_manage_users=self.request.user.has_perm("accounts.manage_users"),
        )
        return context


class LeadListView(StaffPermissionMixin, TemplateView):
    permission_required = "appointments.handle_leads"
    template_name = "dashboard/leads.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        status = self.request.GET.get("status", "")
        leads = Lead.objects.search(self.request.GET.get("q", "").strip())
        if status:
            leads = leads.filter(status=status)
        context.update(page_obj=paginate(self.request, leads, per_page=10), statuses=LeadStatus.choices, status=status, q=self.request.GET.get("q", ""))
        return context


class AppointmentStatusView(LoginRequiredMixin, View):
    """POST status=CONFIRMED|COMPLETED|CANCELED. Answers JSON for fetch() calls."""

    def post(self, request, reference):
        appointment = get_object_or_404(Appointment.objects.select_related("doctor"), reference=reference)
        if not appointment.can_manage(request.user):
            logger.warning("Status change denied ref=%s user=%s", reference, request.user.pk)
            if wants_json(request):
                return JsonResponse({"ok": False, "error": "You cannot manage this appointment."}, status=403)
            raise Http404("Not found")
        form = StatusForm(request.POST)
        error = None
        if form.is_valid():
            try:
                services.change_status(appointment, form.cleaned_data["status"], by=request.user, note=form.cleaned_data["note"])
            except services.BookingError as exc:
                error = str(exc)
        else:
            error = "Unknown status."
        if wants_json(request):
            if error:
                return JsonResponse({"ok": False, "error": error}, status=400)
            return JsonResponse(
                {
                    "ok": True,
                    "reference": appointment.reference,
                    "status": appointment.status,
                    "label": appointment.get_status_display(),
                    "next": [{"value": s, "label": AppointmentStatus(s).label} for s in appointment.allowed_next_statuses()],
                }
            )
        if error:
            messages.error(request, error)
        else:
            messages.success(request, f"{appointment.reference} is now {appointment.get_status_display().lower()}.")
        return redirect(request.POST.get("next") or appointment.get_absolute_url())


class LeadStatusView(StaffPermissionMixin, View):
    permission_required = "appointments.handle_leads"

    def post(self, request, pk):
        lead = get_object_or_404(Lead, pk=pk)
        status = request.POST.get("status")
        if status not in LeadStatus.values:
            return JsonResponse({"ok": False, "error": "Unknown status."}, status=400)
        lead.status = status
        lead.save(update_fields=["status", "updated_at"])
        logger.info("Lead %s → %s by user=%s", lead.reference, status, request.user.pk)
        if wants_json(request):
            return JsonResponse({"ok": True, "status": lead.status, "label": lead.get_status_display()})
        return redirect("dashboard:leads")


class UserListView(StaffPermissionMixin, TemplateView):
    permission_required = "accounts.manage_users"
    template_name = "dashboard/users.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        role = self.request.GET.get("role", "")
        users = User.objects.search(self.request.GET.get("q", "").strip())
        if role:
            users = users.filter(role=role)
        context.update(page_obj=paginate(self.request, users, per_page=12), roles=Role.choices, role=role, q=self.request.GET.get("q", ""))
        return context

    def post(self, request):
        user = get_object_or_404(User, pk=request.POST.get("user"))
        form = UserAccessForm(request.POST, instance=user)
        if user == request.user:
            messages.error(request, "You cannot change your own role or status.")
        elif form.is_valid():
            form.save()
            logger.info("User %s updated by admin %s: role=%s active=%s", user.pk, request.user.pk, user.role, user.is_active)
            messages.success(request, f"{user.display_name} updated.")
        else:
            messages.error(request, "Invalid role.")
        return redirect(request.get_full_path())


# --- Editor --------------------------------------------------------------------------------------
class EditorDashboardView(StaffPermissionMixin, TemplateView):
    permission_required = "doctors.moderate_reviews"
    template_name = "dashboard/editor.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            counts={
                "Treatments": Service.objects.count(),
                "Before/after cases": GalleryCase.objects.count(),
                "Articles": BlogPost.objects.count(),
                "FAQ entries": Faq.objects.count(),
                "Reviews": Review.objects.count(),
            },
            posts=BlogPost.objects.with_translations("en").order_by("-published_at")[:5],
            reviews=paginate(self.request, Review.objects.select_related("doctor", "patient"), per_page=8),
        )
        return context


class ReviewToggleView(StaffPermissionMixin, View):
    permission_required = "doctors.moderate_reviews"

    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk)
        review.is_published = not review.is_published
        review.save(update_fields=["is_published"])
        logger.info("Review %s published=%s by user=%s", review.pk, review.is_published, request.user.pk)
        if wants_json(request):
            return JsonResponse({"ok": True, "published": review.is_published})
        return redirect("dashboard:editor")
