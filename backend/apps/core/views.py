import logging

from django.shortcuts import render
from django.views.generic import TemplateView

from apps.clinic.models import Service
from apps.doctors.forms import DoctorSearchForm
from apps.doctors.models import Doctor
from apps.doctors.views import recent_doctors
from apps.journal.models import BlogPost, Testimonial

logger = logging.getLogger("nuvela.core")


class HomeView(TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        locale = self.request.content_locale
        context.update(
            search_form=DoctorSearchForm(),
            services=Service.objects.active().featured().with_translations(locale)[:4],
            doctors=Doctor.objects.bookable().with_rating().prefetch_related("specialties").with_translations(locale)[:3],
            posts=BlogPost.objects.published().with_translations(locale)[:3],
            testimonials=Testimonial.objects.published().for_locale(locale)[:3],
            recent=recent_doctors(self.request),
        )
        return context


def permission_denied(request, exception=None):
    return render(request, "errors/403.html", status=403)


def page_not_found(request, exception=None):
    return render(request, "errors/404.html", status=404)


def server_error(request):
    logger.error("500 on %s", request.path)
    return render(request, "errors/500.html", status=500)
